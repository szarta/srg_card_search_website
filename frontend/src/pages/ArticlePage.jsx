// src/pages/ArticlePage.jsx
import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import matter from "gray-matter";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import CardLink from "../components/CardLink";
import CardImage from "../components/CardImage";
import DeckGridFromNames from "../components/DeckGridFromNames";
import { cardsByNames } from "../lib/cardIndex";
import { sharedListUrl } from "../lib/decksApi";

// Parse [[[Name]]] (big image) and [[Name]] (link) inline
function renderBracketInline(text, keyPrefix = "t") {
  const parts = [];
  let last = 0;
  const re = /\[\[\[([^\]]+)\]\]\]|\[\[([^\]]+)\]\]/g;
  let m;
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push(text.slice(last, m.index));
    if (m[1]) parts.push(<CardImage key={`${keyPrefix}-${m.index}`} name={m[1].trim()} />);
    else if (m[2]) parts.push(<CardLink key={`${keyPrefix}-${m.index}`} name={m[2].trim()} />);
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

// Map ReactMarkdown children, expanding bracket syntax inside text nodes.
function renderChildrenWithBrackets(children, prefix) {
  const out = [];
  React.Children.forEach(children, (child, idx) => {
    if (typeof child === "string") out.push(...renderBracketInline(child, `${prefix}${idx}`));
    else out.push(child);
  });
  return out;
}

// Parse a ```deck code fence into { names, title }, or null for other fences.
function parseDeckFence(className, children) {
  const lang = (className || "").replace(/^language-/, "");
  if (lang !== "deck") return null;

  const names = String(children || "")
    .split(/\r?\n/)
    .map((s) => s.trim().replace(/^[-*]\s+/, "")) // allow "- Name"
    .filter(Boolean);

  let title = "Deck";
  if (/^title\s*:/i.test(names[0] || "")) {
    const first = names.shift();
    title = first.split(":").slice(1).join(":").trim() || "Deck";
  }
  return { names, title };
}

function indexCardsByName(cards) {
  const cardMap = new Map();
  cards.forEach((card) => {
    if (card?.name) cardMap.set(card.name.toLowerCase(), card);
  });
  return cardMap;
}

// Determine a card's deck slot from its position: first = competitor, second =
// entrance, MainDeckCards are deck slots, everything else is an alternate.
function buildDeckSlot(card, index) {
  if (index === 0) {
    return { slot_type: "COMPETITOR", slot_number: 0, card_uuid: card.db_uuid };
  }
  if (index === 1) {
    return { slot_type: "ENTRANCE", slot_number: 0, card_uuid: card.db_uuid };
  }
  if (card.card_type === "MainDeckCard") {
    const deckNum = card.deck_card_number || index - 1;
    return { slot_type: "DECK", slot_number: deckNum, card_uuid: card.db_uuid };
  }
  return { slot_type: "ALTERNATE", slot_number: 0, card_uuid: card.db_uuid };
}

function buildDeckPayload(names, cardMap) {
  const slots = [];
  const cardUuids = [];
  names.forEach((name, index) => {
    const card = cardMap.get(name.toLowerCase());
    if (!card?.db_uuid) return;
    cardUuids.push(card.db_uuid);
    slots.push(buildDeckSlot(card, index));
  });
  return { slots, cardUuids };
}

// Resolve names to cards, build the deck structure, create a shared list, and
// return the full shareable URL.
async function createSharedDeck(names, title, articleTitle) {
  const data = await cardsByNames(names);

  const cardMap = indexCardsByName(data.rows || []);
  const { slots, cardUuids } = buildDeckPayload(names, cardMap);

  const shareResponse = await fetch(sharedListUrl(), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: title || "Shared Deck",
      description: `Deck from article: ${articleTitle}`,
      card_uuids: cardUuids,
      list_type: "DECK",
      deck_data: {
        spectacle_type: "NEWMAN",
        slots,
      },
    }),
  });
  if (!shareResponse.ok) throw new Error("Failed to create shared list");
  const shareData = await shareResponse.json();
  return `${window.location.origin}${shareData.url}`;
}

// ReactMarkdown component overrides. CodeBlock is supplied by the page so it can
// close over share state.
function buildMarkdownComponents(CodeBlock) {
  return {
    h1: (props) => <h1 className="mt-10 mb-4" {...props} />,
    h2: (props) => <h2 className="mt-10 mb-3" {...props} />,
    h3: (props) => <h3 className="mt-6 mb-2" {...props} />,
    a: (props) => <a className="text-link underline underline-offset-2 hover:text-text" {...props} />,
    ul: (props) => <ul className="list-disc list-outside ml-6 my-4 space-y-2 max-w-[70ch]" {...props} />,
    ol: (props) => <ol className="list-decimal list-outside ml-6 my-4 space-y-2 max-w-[70ch]" {...props} />,
    li: ({ node: _node, children, ...props }) => (
      <li {...props}>
        {renderChildrenWithBrackets(children, "li")}
      </li>
    ),
    p: ({ node: _node, children, ...props }) => (
      <p className="my-4 max-w-[70ch] text-[1.05rem] leading-relaxed" {...props}>
        {renderChildrenWithBrackets(children, "p")}
      </p>
    ),
    td: ({ node: _node, children, ...props }) => (
      <td {...props}>{renderChildrenWithBrackets(children, "td")}</td>
    ),
    // CodeBlock adds its own <pre> for ordinary code; a deck fence renders as
    // a grid, which must not sit inside <pre> (monospace, preserved spaces).
    pre: ({ children }) => <>{children}</>,
    code: CodeBlock,
  };
}

// Front matter dates arrive as Date objects (YAML) or strings; show the
// calendar date as written, whatever the reader's time zone.
function formatArticleDate(d) {
  const iso = d instanceof Date ? d.toISOString().slice(0, 10) : String(d).slice(0, 10);
  const date = new Date(`${iso}T12:00:00`);
  return Number.isNaN(date.getTime())
    ? String(d)
    : date.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
}

function ArticleHeader({ meta }) {
  return (
    <header className="mb-8">
      <p className="eyebrow">
        <a href="/decks" className="text-subtle no-underline hover:text-text">
          ← Deck articles
        </a>
      </p>
      <h1 className="mb-2">{meta.title}</h1>
      {(meta.author || meta.date) && (
        <p className="text-muted m-0">
          {meta.author && (
            <>
              by{" "}
              {meta.author_email ? (
                <a
                  href={`mailto:${meta.author_email}`}
                  className="text-link underline underline-offset-2 hover:text-text"
                >
                  {meta.author}
                </a>
              ) : (
                meta.author
              )}
            </>
          )}
          {meta.date && <>{" · "}{formatArticleDate(meta.date)}</>}
        </p>
      )}
      {meta.video && (
        <div className="mt-6 aspect-video">
          <iframe
            src={meta.video}
            title={meta.title || "Deck Video"}
            className="w-full h-full rounded-lg shadow-lg"
            allowFullScreen
          />
        </div>
      )}
    </header>
  );
}

export default function ArticlePage() {
  const { slug } = useParams();
  const [meta, setMeta] = useState({});
  const [content, setContent] = useState("");
  const [sharing, setSharing] = useState(false);
  const [shareUrl, setShareUrl] = useState("");

  useEffect(() => {
    const url = `/articles/${slug}.md`;
    fetch(url)
      .then((res) => {
        if (!res.ok) throw new Error(`Failed to load ${url}: ${res.status}`);
        return res.text();
      })
      .then((raw) => {
        const { data, content } = matter(raw);
        setMeta(data || {});
        setContent(content || "");
      })
      .catch((err) => {
        console.error("Article load error:", err);
        setContent("# Error loading article");
      });
  }, [slug]);

  if (!content) {
    return <p className="text-subtle">Loading…</p>;
  }

  // Share handler for decks
  const handleShareDeck = async (names, title) => {
    setSharing(true);
    setShareUrl("");

    try {
      const fullUrl = await createSharedDeck(names, title, meta.title || slug);
      setShareUrl(fullUrl);
      await navigator.clipboard.writeText(fullUrl);
    } catch (error) {
      console.error("Share error:", error);
      alert("Failed to create shareable link: " + error.message);
    } finally {
      setSharing(false);
    }
  };

  // Recognize ```deck code fences and render the grid with exports
  const CodeBlock = ({ className, children, ...props }) => {
    // react-markdown 10 has no `inline` flag: inline code has no language and no newline
    const inline = !className && !String(children ?? "").includes("\n");
    if (inline) {
      return (
        <code className={className} {...props}>
          {children}
        </code>
      );
    }

    const deck = parseDeckFence(className, children);
    if (!deck) {
      return (
        <pre className="panel p-4 overflow-x-auto text-sm">
          <code className={className} {...props}>
            {children}
          </code>
        </pre>
      );
    }

    return (
      <DeckGridFromNames
        names={deck.names}
        title={deck.title}
        pageSize={40}
        onShare={() => handleShareDeck(deck.names, deck.title)}
        sharing={sharing}
        shareUrl={shareUrl}
      />
    );
  };

  return (
    <div>
      <article className="w-full">
        <ArticleHeader meta={meta} />

        {/* Markdown Body */}
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={buildMarkdownComponents(CodeBlock)}>
          {content}
        </ReactMarkdown>
      </article>
    </div>
  );
}
