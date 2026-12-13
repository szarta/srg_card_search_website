// Privacy policy for the app, get-diced.com and decks.get-diced.com (the
// decks site's footer links here). Keep it true to what the code does:
// decks_get_diced backend/decks_api/{auth,accounts}.py and sql/002_accounts.sql.

const UPDATED = "December 13, 2026";

function Section({ title, children }) {
  return (
    <section className="mt-8">
      <h2 className="text-xl mb-3">{title}</h2>
      <div className="space-y-3">{children}</div>
    </section>
  );
}

function List({ children }) {
  return <ul className="list-disc ml-6 space-y-1">{children}</ul>;
}

export default function PrivacyPolicy() {
  return (
    <div className="max-w-3xl mx-auto text-muted">
      <h1 className="mb-2 text-text">Privacy Policy</h1>
      <p className="text-subtle text-sm">Last updated: {UPDATED}</p>

      <Section title="Overview">
        <p>
          This policy covers the SRG Collection Manager mobile app ("the app"), the card site
          get-diced.com, and the decks site decks.get-diced.com. In short: the app and the card site
          need no account and keep nothing about you. Accounts on the decks site are optional, and
          hold only what's listed below.
        </p>
      </Section>

      <Section title="The mobile app">
        <List>
          <li>No account or login, no location, no analytics or tracking.</li>
          <li>Your collection and decks are stored on your device only. Uninstalling the app deletes them.</li>
          <li>It downloads card data and images from get-diced.com. Nothing about you is sent with those downloads.</li>
        </List>
      </Section>

      <Section title="get-diced.com">
        <List>
          <li>No accounts and no cookies.</li>
          <li>
            Your browser remembers the search layout you picked (grid or binder) in its own
            storage. It never leaves your device.
          </li>
          <li>
            Like any web server, ours keeps logs of requests (IP address, browser type, page
            requested, time) for security. These are kept for a limited time and not used for
            anything else.
          </li>
        </List>
      </Section>

      <Section title="Accounts on decks.get-diced.com">
        <p>
          You don't need an account to search cards, use the Finish Calculator or open a shared
          list. An account lets you keep your collection and decks, save favorite decks, and
          publish decks if you choose.
        </p>
        <h3 className="text-lg text-text mt-4">What we store</h3>
        <List>
          <li>
            Which service you signed in with (Apple, Discord or Google) and the account ID that
            service gives us for you. This is how we recognise you the next time.
          </li>
          <li>The display name you choose.</li>
          <li>When your account was created and last used.</li>
          <li>What you add: your decks, favorites and collection, as those features arrive.</li>
        </List>
        <h3 className="text-lg text-text mt-4">What we don't store</h3>
        <List>
          <li>
            No email address, even when a sign-in service offers one. We never send you email.
          </li>
          <li>No password: you sign in on Apple's, Discord's or Google's own page.</li>
          <li>No profile picture, contacts, or anything else from your sign-in account.</li>
        </List>
        <p>
          When you sign in, the sign-in service tells us your account ID. Discord and Google also
          send your name, which we only use to suggest a display name. It isn't kept unless you choose
          it. We ask Apple for nothing beyond the ID. Each service's own privacy policy covers what
          it does when you sign in there.
        </p>
        <h3 className="text-lg text-text mt-4">Cookies</h3>
        <p>
          The decks site uses one cookie to keep you signed in. It lasts 30 days from when you last
          used the site, and signing out ends it. While you sign in, a second cookie lasting at most
          10 minutes protects that step from forgery. There are no advertising, analytics or tracking
          cookies, and none on get-diced.com.
        </p>
        <h3 className="text-lg text-text mt-4">Private and public decks</h3>
        <p>
          Decks are private by default: only you can see them. If you make a deck public, anyone can
          see it along with your display name, or the author you credit for it.
        </p>
        <h3 className="text-lg text-text mt-4">Deleting your account</h3>
        <p>
          We don't delete accounts for being unused: take a break from the game for years and your
          decks and collection will still be here when you sign in again.
        </p>
        <p>
          Delete your account any time from the Your account page. Your account, sign-in links,
          decks, favorites and collection are removed from the site immediately. Copies remain only
          in encrypted backups until those expire: 14 days on the server, and up to 60 days in
          off-site daily copies, with monthly copies kept longer.
        </p>
      </Section>

      <Section title="Shared lists">
        <p>
          Sharing a deck or list from the app or this site uploads its cards, plus the name and
          description you give it, and creates a link. Anyone with the link can open it. Shared lists
          aren't tied to an account or to you. A list nobody opens for 6 months is deleted. To have
          one removed sooner, contact us with its link.
        </p>
      </Section>

      <Section title="Who else sees your data">
        <p>
          We don't sell or share personal data. The sites run on servers we rent from a hosting
          provider. Card images are served by get-diced.com. Nothing is sent to analytics or
          advertising services.
        </p>
      </Section>

      <Section title="Children">
        <p>Accounts on the decks site are not intended for children under 13.</p>
      </Section>

      <Section title="Changes to this policy">
        <p>
          We'll post any change here and update the date at the top. If a change affects what we
          store about account holders, the decks site will say so.
        </p>
      </Section>

      <Section title="Contact">
        <p>
          Questions, or a shared list to remove: open an issue on our{" "}
          <a href="https://github.com/szarta/srg_card_search_website" target="_blank" rel="noreferrer">
            GitHub repository
          </a>
          .
        </p>
      </Section>

      <p className="mt-10 pt-6 border-t border-line text-sm text-subtle">
        SRG Collection Manager and Get-Diced are unofficial fan projects. All SRG Supershow card
        properties are copyright SRG Universe. These projects are not supported or endorsed by the
        game or its creators.
      </p>
    </div>
  );
}
