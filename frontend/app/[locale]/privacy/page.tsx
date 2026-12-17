import { LegalPage, OperatorFact, Section } from "@/components/legal/LegalPage";
import { operator } from "@/lib/operator";
import { TURNSTILE_SITE_KEY } from "@/lib/turnstile";

export const metadata = { title: "Privacy — ShortPulse" };

export default function Privacy() {
  return (
    <LegalPage title="Privacy" updated="December 2026">
      <Section title="What is stored">
        <p>
          Your email address, because that is how you sign in. If you sign in with Google, also
          the name and profile picture Google returns with it — see below. There is no password
          to store either way. For each project: the topic or script you gave, the generated scene breakdown and
          caption timings, and the rendered video. If you uploaded a video, that file too.
          A ledger of credits bought, spent and refunded.
        </p>
        <p>
          Visits are counted by the site itself, and only counted: the page you open, the site
          that linked you here (its name, not the full address), whether you are on a phone or a
          computer, the language, and a few steps such as asking for a plan or starting a
          purchase. You are recognised for one day only, by a one-way code made from that day,
          your IP address and your browser — the address itself is never stored, and the next
          day the code is different, so no visit can be linked to another day, to your account
          or to you. No cookie is set for it and nothing is sent to anyone else. If your browser
          sends Do Not Track or Global Privacy Control, nothing is counted at all.
        </p>
        <p>
          When you rate a video, the stars and anything you write are stored with it, so we can
          see what to fix.
        </p>
        <p>
          No third-party analytics, no tracking pixels, no advertising identifiers, no
          third-party scripts on the page
          {TURNSTILE_SITE_KEY ? (
            <>
              {" "}
              — with one exception: the sign-in screen loads Cloudflare Turnstile, which checks
              that whoever is signing in with an email address is a person and not a script. It
              sets no cookies and is used for nothing else; Cloudflare&apos;s handling of it is
              described in its own privacy policy.
            </>
          ) : (
            "."
          )}
        </p>
      </Section>

      <Section title="Cookies and browser storage">
        <p>
          One cookie, <code>NEXT_LOCALE</code>, which remembers the language you chose. Your
          browser&apos;s local storage holds your sign-in session (kept there by Supabase, so you
          stay signed in) and a few settings: your accent colour, whether the sidebar and the
          trends panel are open, the trends region, and an invite code you arrived with until you
          sign up.
        </p>
        <p>
          All of it is needed for the site to work the way you set it, none of it is read by
          anyone else, and none of it follows you to other sites — which is why there is no
          cookie banner to click through. Clearing your browser&apos;s site data removes it and
          signs you out.
        </p>
      </Section>

      <Section title="Google user data">
        <p>
          ShortPulse receives data from Google in two places, and only when you start it.
        </p>
        <p>
          <strong className="text-white">Signing in with Google.</strong> Google returns your
          email address, your name and your profile picture (the <code>openid</code>,{" "}
          <code>email</code> and <code>profile</code> scopes). The email identifies your account
          and is where receipts go; the name and picture are shown only to you, in the app. None
          of it is used for anything else.
        </p>
        <p>
          <strong className="text-white">Connecting a YouTube channel.</strong> ShortPulse asks
          for one YouTube permission, <code>youtube.upload</code>, which lets it upload a video to
          your channel and nothing more — it cannot read your channel, your existing videos, your
          comments or your analytics. It is used for exactly one thing: uploading a video you
          made in ShortPulse, with the title and description you gave it, when you press
          Publish, or automatically after a render if you turned that on for the channel. Nothing
          is ever uploaded that you did not make and ask to publish.
        </p>

        <p className="mt-2 font-medium text-white">How it is used</p>
        <ul className="ml-4 flex list-disc flex-col gap-1.5">
          <li>To sign you in and keep your projects under your account.</li>
          <li>To upload the videos you choose to your YouTube channel.</li>
        </ul>
        <p>
          It is not used for advertising, not sold, not used to build profiles, and not used to
          train or improve any AI or machine-learning model — ours or anyone else&apos;s.
        </p>

        <p className="mt-2 font-medium text-white">Who it is shared with</p>
        <p>
          Nobody, beyond what is needed to provide the two features above. The videos you
          publish go to YouTube, which is Google. Your account record is stored with Supabase,
          the database provider named below, which processes it on ShortPulse&apos;s behalf and
          may not use it for anything else. Google user data is not transferred or disclosed to
          any other party, except where the law requires it.
        </p>

        <p className="mt-2 font-medium text-white">How it is protected</p>
        <ul className="ml-4 flex list-disc flex-col gap-1.5">
          <li>
            Every connection to ShortPulse, and from ShortPulse to Google, is encrypted in
            transit (HTTPS/TLS).
          </li>
          <li>
            The YouTube access and refresh tokens are encrypted before they are written to the
            database (Fernet: AES-128 with an HMAC, so a tampered token is rejected rather than
            used). The key is held in the server&apos;s environment, never in the database, so a
            copy of the database does not contain usable tokens.
          </li>
          <li>
            Tokens are never written to logs or sent to the browser, and only the server process
            that performs uploads can decrypt them.
          </li>
          <li>
            Access to the production database and server is limited to the operator named
            below.
          </li>
        </ul>

        <p className="mt-2 font-medium text-white">Keeping and deleting it</p>
        <p>
          Disconnecting a channel in ShortPulse deletes its stored tokens straight away; a record
          of which videos were published is kept so your library stays accurate. Deleting your
          account deletes your Google profile data, your connections and their tokens. You can
          also withdraw ShortPulse&apos;s access at any time from your Google Account, at{" "}
          <a
            href="https://myaccount.google.com/permissions"
            className="underline underline-offset-2 hover:text-white"
          >
            myaccount.google.com/permissions
          </a>
          .
        </p>

        <p>
          ShortPulse&apos;s use and transfer of information received from Google APIs adheres to
          the{" "}
          <a
            href="https://developers.google.com/terms/api-services-user-data-policy"
            className="underline underline-offset-2 hover:text-white"
          >
            Google API Services User Data Policy
          </a>
          , including the Limited Use requirements.
        </p>
      </Section>

      <Section title="TikTok user data">
        <p>
          When you connect a TikTok account, TikTok tells ShortPulse the account&apos;s id and
          display name (<code>user.info.basic</code>), and gives it permission to send videos to
          that account: as a draft in your TikTok inbox (<code>video.upload</code>) or, where
          offered, as a post (<code>video.publish</code>).
        </p>
        <p>
          Before a post, ShortPulse asks TikTok which account it would go to and what that account
          may choose — its name and picture, the privacy levels it allows, whether comments, duets
          and stitches are switched on, and the longest video it may post — and shows it to you on
          the publishing form. That answer is used for that form and not stored.
        </p>
        <p>
          A video is only sent when you press the button for it, with the caption, privacy and
          interaction settings you chose. Automatic publishing only ever sends drafts, which you
          finish in the TikTok app. The access tokens are encrypted before they are stored;
          disconnecting the account deletes them, and you can also remove ShortPulse&apos;s access
          from TikTok&apos;s own settings. None of it is used for advertising, sold, or used to
          train any model.
        </p>
      </Section>

      <Section title="What leaves the server">
        <p>Only these, and only what each one needs:</p>
        <ul className="ml-4 flex list-disc flex-col gap-1.5">
          <li>
            <strong className="text-white">Supabase</strong> — sign-in and the database.
            Holds your email and your projects.
          </li>
          <li>
            <strong className="text-white">Stripe</strong> — payments. Card details go
            straight to Stripe and never reach this application.
          </li>
          <li>
            <strong className="text-white">Pexels</strong> — receives the search keywords for
            each scene when you use the stock footage mode. Not your topic, and nothing that
            identifies you.
          </li>
          <li>
            <strong className="text-white">OpenAI</strong> — on the hosted service, receives
            the topic or script to write the scene breakdown from; the transcript of an
            uploaded video when you translate its captions, dub it or cut clips from it; and
            the audio of an uploaded video longer than three minutes, which it transcribes.
            Under OpenAI&apos;s API terms that data is not used to train its models.
            Self-hosted installs use a local model and send nothing.
          </li>
          <li>
            <strong className="text-white">Replicate</strong> — receives one image prompt per
            scene, and returns the generated image, when you pick the AI-stills mode on the
            hosted service. Those prompts are written from your topic, so unlike the Pexels
            keywords above they usually describe what your video is about. Nothing that
            identifies you is sent with them. Self-hosted installs with a GPU generate the
            images on your own machine and send nothing.
          </li>
          <li>
            <strong className="text-white">YouTube, Instagram, Facebook and TikTok</strong> —
            receive a video, its title and its description when you publish to an account you
            connected, and nothing when you have not. Each connection&apos;s tokens are stored
            encrypted as described above.
          </li>
          <li>
            <strong className="text-white">Sentry</strong> — crash reports, if enabled.
            Configured not to include request contents.
          </li>
        </ul>
      </Section>

      <Section title="Voice and video">
        <p>
          Voiceovers are synthesised locally with Piper, and captions are timed locally with
          Whisper. Neither your script nor your uploaded video is sent to a speech service.
        </p>
      </Section>

      <Section title="How long">
        <p>
          Projects and their videos stay until you delete them. Deleting a project removes the
          video and every file it produced, not just the database row. Working files are
          discarded automatically as soon as a render finishes.
        </p>
        <p>
          The credit ledger is append-only and is kept for as long as the account exists,
          because it is also the record of what you paid.
        </p>
      </Section>

      <Section title="Who is responsible">
        <p>
          This service is run by{" "}
          <strong className="text-white">
            <OperatorFact value={operator.name} missing="NEXT_PUBLIC_OPERATOR_NAME is unset" />
          </strong>
          , <OperatorFact value={operator.address} missing="NEXT_PUBLIC_OPERATOR_ADDRESS is unset" />
          {operator.taxId ? ` (${operator.taxId})` : ""}, who is the data controller for
          everything described here.
        </p>
        <p>
          Contact for anything on this page, including the requests below:{" "}
          {operator.email ? (
            <a href={`mailto:${operator.email}`} className="underline underline-offset-2 hover:text-white">
              {operator.email}
            </a>
          ) : (
            <OperatorFact missing="NEXT_PUBLIC_OPERATOR_EMAIL is unset" />
          )}
          .
        </p>
      </Section>

      <Section title="Your rights">
        <p>
          You can ask for a copy of your data, for it to be corrected, or for the account and
          everything in it to be deleted. Write to the address above and it will be done. If you
          think the law has been broken, you can also complain to your national data protection
          authority.
        </p>
      </Section>

      <Section title="Where it is">
        <p>
          Data is held in{" "}
          <OperatorFact
            value={operator.dataRegion}
            missing="NEXT_PUBLIC_OPERATOR_DATA_REGION is unset"
          />
          . Stripe, OpenAI and Replicate process some of it outside that region under their own
          transfer safeguards.
        </p>
      </Section>
    </LegalPage>
  );
}
