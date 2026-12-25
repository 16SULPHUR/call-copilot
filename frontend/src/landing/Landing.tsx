// What a stranger sees first. It has to answer one question: what is this for?
//
// The answer is shown more than told. MiniCall plays a short call, and you watch the form fill in.

import { type ReactNode, useEffect } from "react";
import type { AppInfo, Me } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { link, navigate } from "../router.ts";
import { Icon } from "../shell/Icon.tsx";
import { Logo } from "../shell/Logo.tsx";
import { MiniCall } from "./MiniCall.tsx";

type Props = {
  info: AppInfo | null;
  me: Me | null;
  problem: string | null; // the backend can't be reached
  tryDemo: () => Promise<void>;
};

export function Landing({ info, me, problem, tryDemo }: Props) {
  useEffect(() => {
    document.title = "Call Copilot";
  }, []);
  const start = <Start info={info} me={me} noBackend={problem} tryDemo={tryDemo} />;

  return (
    <div className="landing">
      <header className="landing-top">
        <Logo />
        {me ? <a {...link("/")}>Back to the app</a> : <a {...link("/sign-in")}>Sign in</a>}
      </header>
      <main>
        <section className="hero">
          <div className="hero-text">
            <h1>People talk to people. The AI does the typing.</h1>
            <p>
              Call Copilot listens while a customer talks to your support team. It looks things up, fills in
              the forms and writes the notes. The talking stays with a person.
            </p>
            {start}
          </div>
          <MiniCall />
        </section>

        <section className="why">
          <h2>Nobody likes to be helped by a robot</h2>
          <p>
            But a support person has to search, type and take notes while somebody is talking to them. So half
            of their attention goes to the screen. The copilot takes over the screen, and gives them back to
            the customer.
          </p>
        </section>

        <section className="steps" aria-label="One call, from start to end">
          <Step title="The phone rings, and you know why" picture={<Ringing />}>
            The number tells the copilot who it is. Before you say hello, you see their orders, their open
            requests, and the likely reason for the call.
          </Step>
          <Step title="You talk, and the form fills itself in" picture={<Filling />}>
            The conversation is written down as you speak. When it is clear what the customer needs, the right
            form opens. Every value shows the words it came from, marked in yellow.
          </Step>
          <Step title="You hang up, and the notes are there" picture={<Notes />}>
            What it was about, how it ended, and what you promised. You read it, correct it if you need to, and
            save it.
          </Step>
          <Step title="No promise gets lost" picture={<PromiseCard />}>
            What you promised is on the home page until it is done. If the customer calls again, whoever
            answers sees it first.
          </Step>
        </section>

        <section className="never">
          <h2>What it never does</h2>
          <ul>
            <li>
              <strong>It never talks to the customer.</strong> It doesn't tell you what to say, either.
            </li>
            <li>
              <strong>It never saves anything on its own.</strong> It proposes, and you press Approve.
            </li>
            <li>
              <strong>It never keeps the sound.</strong> Only the written conversation is stored.
            </li>
          </ul>
        </section>

        <section className="inside">
          <h2>What happens to a sentence</h2>
          <ol>
            <li>The customer says it.</li>
            <li>It appears as text on your screen.</li>
            <li>Google's Gemini reads it, and proposes values for the form.</li>
            <li>Our own code checks each one. Were those words really said? Is that a real date?</li>
            <li>You see it, and you decide.</li>
          </ol>
        </section>

        <section className="end">
          <h2>Take a call yourself</h2>
          <p>It takes about three minutes. Turn your sound on, and somebody will ring.</p>
          {start}
        </section>
      </main>
      <footer>
        <p>
          A learning project. The company, its customers and their orders are made up. The voices are
          computer voices.
        </p>
      </footer>
    </div>
  );
}

type StartProps = Omit<Props, "problem"> & { noBackend: string | null };

function Start({ info, me, noBackend, tryDemo }: StartProps) {
  const { busy, problem, run } = useAction();
  if (me) {
    return (
      <div className="start">
        <button type="button" className="main" onClick={() => navigate("/")}>
          Open the app
        </button>
      </div>
    );
  }
  return (
    <div className="start">
      {info?.demo && (
        <button type="button" className="main" disabled={busy} onClick={() => run(tryDemo)}>
          Try the demo
          <Icon name="arrow" />
        </button>
      )}
      {info && !info.demo && (
        <button type="button" className="main" onClick={() => navigate("/sign-in")}>
          Sign in
        </button>
      )}
      {info?.demo && <p>No account needed. You get your own copy, with made-up customers.</p>}
      {(problem ?? noBackend) && <p role="alert">{problem ?? noBackend}</p>}
    </div>
  );
}

type StepProps = { title: string; picture: ReactNode; children: string };

function Step({ title, picture, children }: StepProps) {
  return (
    <article>
      <div>
        <h2>{title}</h2>
        <p>{children}</p>
      </div>
      {/* Only decoration for the text beside it, so a screen reader skips it. */}
      <div className="picture" aria-hidden="true">
        {picture}
      </div>
    </article>
  );
}

const Ringing = () => (
  <div className="card ring">
    <span>Ringing</span>
    <strong className="name">Sunita Rao</strong>
    <span>Pune · Speaks Hindi, Marathi</span>
    <span className="because">Her mixer grinder is late</span>
  </div>
);

const Filling = () => (
  <div className="card">
    <p className="said">
      “Haan, isi number pe. <mark>Shaam ko paanch baje ke baad.</mark>”
    </p>
    <span className="small">Yes, on this number. In the evening, after five.</span>
    <div className="value">
      <span>Call back after</span>
      <strong>5:00 pm</strong>
    </div>
  </div>
);

const Notes = () => (
  <div className="card">
    <span>Call summary</span>
    <p>
      <mark>Her order is late and she needs it before Sunday. She doesn't want a refund.</mark>
    </p>
    <div className="value">
      <span>We promised</span>
      <strong>Call with a delivery date</strong>
    </div>
  </div>
);

const PromiseCard = () => (
  <div className="card due">
    <span className="box" />
    <div>
      <strong>Call with a delivery date</strong>
      <span>Sunita Rao</span>
    </div>
    <span className="when">Today</span>
  </div>
);
