import React, { useState, useEffect, Fragment } from "react";
import { useSearchParams } from "react-router-dom";

const STATS = ["power", "technique", "agility", "strike", "submission", "grapple"];

const DEFAULT_PLAYER_STATS = {
  power: 10,
  technique: 9,
  agility: 8,
  strike: 7,
  submission: 6,
  grapple: 5,
};

const DEFAULT_OPPONENT_STATS = {
  power: 10,
  technique: 9,
  agility: 8,
  strike: 7,
  submission: 6,
  grapple: 5,
};

const ZERO_STATS = {
  power: 0,
  technique: 0,
  agility: 0,
  strike: 0,
  submission: 0,
  grapple: 0,
};

const STAT_COLORS = {
  power: "text-red-400",
  technique: "text-orange-400",
  agility: "text-green-400",
  strike: "text-yellow-400",
  submission: "text-purple-400",
  grapple: "text-blue-400",
};

const STAT_LABELS = {
  power: "Power",
  technique: "Technique",
  agility: "Agility",
  strike: "Strike",
  submission: "Submission",
  grapple: "Grapple",
};

/* ----- Calculation logic ported from Python ----- */

// Count opponent stats that can break out of a finish at the given value/penalty.
// Special rule at CM0: a stat of 10 ALWAYS breaks out.
function countBreakoutStats(opponentStats, finishValue, penalty, crowdMeter) {
  return STATS.filter((stat) => {
    const val = opponentStats[stat];
    if (crowdMeter === 0 && val === 10) return true;
    return val - penalty >= finishValue;
  }).length;
}

// Probability the opponent breaks out of a single finish die face.
function breakoutProbForFinish(
  finishValue,
  opponentStats,
  breakoutAttempts,
  crowdMeter,
  opponentPenalties
) {
  // Automatic success — opponent cannot break out
  if (finishValue >= 11 && crowdMeter > 0) return 0.0;

  if (opponentPenalties) {
    // P(all attempts fail) = product of individual failure probabilities
    let probAllFail = 1.0;
    for (let attemptIdx = 0; attemptIdx < breakoutAttempts; attemptIdx++) {
      const penalty =
        attemptIdx < opponentPenalties.length ? opponentPenalties[attemptIdx] : 0;
      const canBreakout = countBreakoutStats(opponentStats, finishValue, penalty, crowdMeter);
      probAllFail *= 1 - canBreakout / 6;
    }
    return 1 - probAllFail;
  }

  // Standard logic: all attempts use the same probability
  const canBreakout = countBreakoutStats(opponentStats, finishValue, 0, crowdMeter);
  return 1 - Math.pow(1 - canBreakout / 6, breakoutAttempts);
}

// Average breakout probability across all 6 die faces (reroll keeps the better roll).
function averageBreakout(breakoutProbs, allowReroll) {
  if (!allowReroll) {
    return breakoutProbs.reduce((a, b) => a + b, 0) / 6;
  }
  let totalProb = 0;
  for (let prob1 of breakoutProbs) {
    for (let prob2 of breakoutProbs) {
      // Player chooses the better roll (lower breakout probability)
      totalProb += Math.min(prob1, prob2);
    }
  }
  return totalProb / 36;
}

function calculateBreakoutProbability(
  playerStats,
  opponentStats,
  finishBonuses,
  allowReroll = false,
  breakoutAttempts = 3,
  crowdMeter = 0,
  opponentPenalties = null
) {
  const finishValues = STATS.map(
    (stat) => playerStats[stat] + (finishBonuses[stat] || 0) + crowdMeter
  );

  const breakoutProbs = finishValues.map((finishValue) =>
    breakoutProbForFinish(
      finishValue,
      opponentStats,
      breakoutAttempts,
      crowdMeter,
      opponentPenalties
    )
  );

  return averageBreakout(breakoutProbs, allowReroll);
}

// Success-rate breakdown across crowd-meter levels 0–5.
function computeCmResults(
  playerStats,
  opponentStats,
  opponentModifiers,
  finishBonuses,
  allowReroll,
  breakoutAttempts,
  breakoutPenalties
) {
  // Apply opponent modifiers to opponent stats
  const effectiveOpponentStats = {};
  Object.keys(opponentStats).forEach((stat) => {
    effectiveOpponentStats[stat] = opponentStats[stat] + (opponentModifiers[stat] || 0);
  });

  const cmResults = [];
  for (let cm = 0; cm <= 5; cm++) {
    const breakoutProb = calculateBreakoutProbability(
      playerStats,
      effectiveOpponentStats,
      finishBonuses,
      allowReroll,
      breakoutAttempts,
      cm,
      breakoutPenalties
    );
    cmResults.push({ cm, breakout: breakoutProb, success: 1 - breakoutProb });
  }
  return cmResults;
}

/* ----- URL state (de)serialization ----- */

function readStatGroup(searchParams, prefix, defaults) {
  const out = {};
  STATS.forEach((stat) => {
    const val = searchParams.get(`${prefix}${stat}`);
    out[stat] = val ? parseInt(val) : defaults[stat];
  });
  return out;
}

function loadStateFromParams(searchParams) {
  const rerolls = searchParams.get("rerolls");
  const attempts = searchParams.get("attempts");

  let breakoutAttempts = null;
  let breakoutPenalties = null;
  if (attempts) {
    breakoutAttempts = parseInt(attempts);
    breakoutPenalties = [];
    for (let i = 0; i < breakoutAttempts; i++) {
      const val = searchParams.get(`pen_${i}`);
      breakoutPenalties.push(val ? parseInt(val) : 0);
    }
  }

  return {
    name: searchParams.get("name") || "",
    playerStats: readStatGroup(searchParams, "p_", DEFAULT_PLAYER_STATS),
    finishBonuses: readStatGroup(searchParams, "b_", ZERO_STATS),
    opponentStats: readStatGroup(searchParams, "o_", DEFAULT_OPPONENT_STATS),
    opponentModifiers: readStatGroup(searchParams, "om_", ZERO_STATS),
    numRerolls: rerolls ? parseInt(rerolls) : null,
    breakoutAttempts,
    breakoutPenalties,
  };
}

function buildParams(state) {
  const params = new URLSearchParams();
  if (state.resultName) params.set("name", state.resultName);

  // Player stats (always) + finish bonuses (only if non-zero)
  STATS.forEach((stat) => params.set(`p_${stat}`, state.playerStats[stat]));
  STATS.forEach((stat) => {
    if (state.finishBonuses[stat] !== 0) params.set(`b_${stat}`, state.finishBonuses[stat]);
  });

  // Opponent stats (always) + modifiers (only if non-zero)
  STATS.forEach((stat) => params.set(`o_${stat}`, state.opponentStats[stat]));
  STATS.forEach((stat) => {
    if (state.opponentModifiers[stat] !== 0) {
      params.set(`om_${stat}`, state.opponentModifiers[stat]);
    }
  });

  if (state.numRerolls > 0) params.set("rerolls", state.numRerolls);
  params.set("attempts", state.breakoutAttempts);

  // Breakout penalties (only if non-zero)
  state.breakoutPenalties.forEach((pen, idx) => {
    if (pen !== 0) params.set(`pen_${idx}`, pen);
  });

  return params;
}

// Success level as a word, so the result never depends on colour.
function successLevel(success) {
  if (success >= 0.99) return "Certain";
  if (success >= 0.75) return "Strong";
  if (success >= 0.5) return "Moderate";
  if (success >= 0.25) return "Weak";
  return "Low";
}

/* ----- Presentational components ----- */

// A competitor's six stat rows: name, value, and a secondary (bonus/modifier) input.
function StatInputGroup({ idPrefix, values, secondary, secondaryLabel, onValueChange, onSecondaryChange }) {
  return (
    <div className="grid grid-cols-[minmax(6.5rem,1fr)_minmax(0,1fr)_minmax(0,1fr)] gap-x-2 gap-y-2 items-center">
      <span />
      <span className="eyebrow">Value</span>
      <span className="eyebrow">{secondaryLabel}</span>
      {STATS.map((stat) => (
        <Fragment key={stat}>
          <label htmlFor={`${idPrefix}-${stat}`} className={`font-semibold ${STAT_COLORS[stat]}`}>
            {STAT_LABELS[stat]}
          </label>
          <input
            id={`${idPrefix}-${stat}`}
            type="number"
            inputMode="numeric"
            min="1"
            max="30"
            value={values[stat]}
            onChange={(e) => onValueChange(stat, e.target.value)}
            className="field w-full min-w-0"
          />
          <input
            type="number"
            inputMode="numeric"
            aria-label={`${STAT_LABELS[stat]} ${secondaryLabel.toLowerCase()}`}
            value={secondary[stat]}
            onChange={(e) => onSecondaryChange(stat, e.target.value)}
            className="field w-full min-w-0"
          />
        </Fragment>
      ))}
    </div>
  );
}

function ResultsTable({ results, resultName }) {
  return (
    <section className="panel mt-8 p-4 sm:p-6" aria-labelledby="results-title">
      <p className="eyebrow">Results</p>
      <h2 id="results-title" className="mb-4">
        {resultName || "Finish odds by crowd meter"}
      </h2>

      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-line text-sm text-subtle">
            <th scope="col" className="py-2 pr-3 font-semibold w-[5.5rem]">
              Crowd meter
            </th>
            <th scope="col" className="py-2 pr-3 font-semibold">
              Success
            </th>
            <th scope="col" className="py-2 font-semibold text-right w-[6rem]">
              Breakout
            </th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => {
            const pct = r.success * 100;
            return (
              <tr key={r.cm} className="border-b border-line last:border-0">
                <th scope="row" className="py-3 pr-3 font-heading text-xl">
                  {r.cm}
                </th>
                <td className="py-3 pr-3">
                  <div className="flex items-baseline justify-between gap-2 mb-1">
                    <span className="text-lg font-bold tabular-nums">{pct.toFixed(1)}%</span>
                    <span className="text-sm text-muted">{successLevel(r.success)}</span>
                  </div>
                  {/* length carries the value; one colour throughout */}
                  <div className="h-2 rounded-full bg-surface-2 overflow-hidden" aria-hidden="true">
                    <div className="h-full rounded-full bg-gold" style={{ width: `${Math.min(pct, 100)}%` }} />
                  </div>
                </td>
                <td className="py-3 text-right tabular-nums text-muted">{(r.breakout * 100).toFixed(1)}%</td>
              </tr>
            );
          })}
        </tbody>
      </table>

      <p className="mt-4 text-sm text-subtle">
        Success is the chance the finish works at that crowd meter; breakout is the chance your
        opponent breaks out. The page address now holds all your inputs, so you can copy it to
        share this result.
      </p>
    </section>
  );
}

export default function FinishCalculator() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [resultName, setResultName] = useState("");
  const [playerStats, setPlayerStats] = useState(DEFAULT_PLAYER_STATS);
  const [finishBonuses, setFinishBonuses] = useState(ZERO_STATS);
  const [numRerolls, setNumRerolls] = useState(0);
  const [opponentStats, setOpponentStats] = useState(DEFAULT_OPPONENT_STATS);
  const [opponentModifiers, setOpponentModifiers] = useState(ZERO_STATS);
  const [breakoutAttempts, setBreakoutAttempts] = useState(3);
  const [breakoutPenalties, setBreakoutPenalties] = useState([0, 0, 0]);
  const [results, setResults] = useState(null);

  // Load state from URL on mount
  useEffect(() => {
    const s = loadStateFromParams(searchParams);
    setResultName(s.name);
    setPlayerStats(s.playerStats);
    setFinishBonuses(s.finishBonuses);
    setOpponentStats(s.opponentStats);
    setOpponentModifiers(s.opponentModifiers);
    if (s.numRerolls !== null) setNumRerolls(s.numRerolls);
    if (s.breakoutAttempts !== null) {
      setBreakoutAttempts(s.breakoutAttempts);
      setBreakoutPenalties(s.breakoutPenalties);
    }
    // A shared link shows its result straight away
    if ([...searchParams.keys()].length > 0) {
      const rerolls = s.numRerolls ?? numRerolls;
      const attempts = s.breakoutAttempts ?? breakoutAttempts;
      const penalties = s.breakoutAttempts !== null ? s.breakoutPenalties : breakoutPenalties;
      setResults(
        computeCmResults(
          s.playerStats,
          s.opponentStats,
          s.opponentModifiers,
          s.finishBonuses,
          rerolls > 0,
          attempts,
          penalties
        )
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const updateURL = () => {
    setSearchParams(
      buildParams({
        resultName,
        playerStats,
        finishBonuses,
        opponentStats,
        opponentModifiers,
        numRerolls,
        breakoutAttempts,
        breakoutPenalties,
      }),
      { replace: true }
    );
  };

  const handlePlayerStatChange = (stat, value) => {
    const num = parseInt(value) || 0;
    setPlayerStats({ ...playerStats, [stat]: Math.max(1, Math.min(30, num)) });
  };

  const handleFinishBonusChange = (stat, value) => {
    const num = parseInt(value) || 0;
    setFinishBonuses({ ...finishBonuses, [stat]: num });
  };

  const handleOpponentStatChange = (stat, value) => {
    const num = parseInt(value) || 0;
    setOpponentStats({ ...opponentStats, [stat]: Math.max(1, Math.min(30, num)) });
  };

  const handleOpponentModifierChange = (stat, value) => {
    const num = parseInt(value) || 0;
    setOpponentModifiers({ ...opponentModifiers, [stat]: num });
  };

  const handleBreakoutAttemptsChange = (value) => {
    const num = Math.max(1, Math.min(10, parseInt(value) || 3));
    setBreakoutAttempts(num);
    setBreakoutPenalties(Array(num).fill(0));
  };

  const handleBreakoutPenaltyChange = (index, value) => {
    const num = parseInt(value) || 0;
    const newPenalties = [...breakoutPenalties];
    newPenalties[index] = num;
    setBreakoutPenalties(newPenalties);
  };

  const calculateResults = () => {
    setResults(
      computeCmResults(
        playerStats,
        opponentStats,
        opponentModifiers,
        finishBonuses,
        numRerolls > 0,
        breakoutAttempts,
        breakoutPenalties
      )
    );
    updateURL();
  };

  return (
    <div>
      <p className="eyebrow">Tools</p>
      <h1 className="mb-2">Finish Calculator</h1>
      <p className="text-muted mb-6 max-w-2xl">
        The chance your finish works at each crowd meter, from both competitors' stats, your
        re-rolls and the opponent's breakout attempts.
      </p>

      <div className="mb-6 grid gap-1 max-w-xl">
        <label htmlFor="result-name" className="eyebrow">
          Result name
        </label>
        <input
          id="result-name"
          type="text"
          value={resultName}
          onChange={(e) => setResultName(e.target.value)}
          placeholder="Optional, e.g. Mr. Soleil – Sicilian Sun"
          className="field w-full"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
        {/* Player Stats */}
        <section className="panel p-4 sm:p-6">
          <h2 className="text-text mb-4">Your competitor</h2>

          <StatInputGroup
            idPrefix="you"
            values={playerStats}
            secondary={finishBonuses}
            secondaryLabel="Bonus"
            onValueChange={handlePlayerStatChange}
            onSecondaryChange={handleFinishBonusChange}
          />

          <div className="mt-5">
            <label htmlFor="rerolls" className="eyebrow block mb-1">Finish re-rolls</label>
            <input
              type="number"
              min="0"
              max="5"
              id="rerolls"
              value={numRerolls}
              onChange={(e) => setNumRerolls(Math.max(0, parseInt(e.target.value) || 0))}
              className="field w-full min-w-0"
            />
            <p className="text-sm text-subtle mt-1">
              Number of times you can re-roll the finish roll
            </p>
          </div>
        </section>

        {/* Opponent Stats */}
        <section className="panel p-4 sm:p-6">
          <h2 className="text-text mb-4">Opponent</h2>

          <StatInputGroup
            idPrefix="opp"
            values={opponentStats}
            secondary={opponentModifiers}
            secondaryLabel="Modifier"
            onValueChange={handleOpponentStatChange}
            onSecondaryChange={handleOpponentModifierChange}
          />

          <div className="mt-5">
            <label htmlFor="breakouts" className="eyebrow block mb-1">Breakout attempts</label>
            <input
              type="number"
              min="1"
              max="10"
              id="breakouts"
              value={breakoutAttempts}
              onChange={(e) => handleBreakoutAttemptsChange(e.target.value)}
              className="field w-full min-w-0"
            />
          </div>

          <div className="mt-4">
            <p className="eyebrow mb-1">Breakout penalties</p>
            <div className="space-y-2">
              {breakoutPenalties.map((penalty, idx) => (
                <div key={idx} className="grid grid-cols-2 gap-2 items-center">
                  <label htmlFor={`penalty-${idx}`} className="text-sm text-muted">
                    Attempt {idx + 1}
                  </label>
                  <input
                    id={`penalty-${idx}`}
                    type="number"
                    value={penalty}
                    onChange={(e) => handleBreakoutPenaltyChange(idx, e.target.value)}
                    className="field w-full min-w-0"
                  />
                </div>
              ))}
            </div>
            <p className="text-sm text-subtle mt-2">
              Penalty to opponent stats for each breakout attempt
            </p>
          </div>
        </section>
      </div>

      {/* Calculate Button */}
      <div className="mt-6 flex justify-center">
        <button onClick={calculateResults} className="btn btn-primary w-full sm:w-auto px-10 text-base">
          Calculate
        </button>
      </div>

      {/* Results */}
      {results && <ResultsTable results={results} resultName={resultName} />}
    </div>
  );
}
