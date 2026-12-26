// What a stranger sees first. It has to answer one question: what is this for?
//
// The answer is shown more than told. MiniCall plays a short call, and you watch the form fill in. Flow
// shows the way of a call through the whole system. The platforms can be clicked.

import { type ReactNode, useEffect } from "react";
import type { AppInfo, Me } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { link, navigate } from "../router.ts";
import { BrandLogo } from "../platforms/BrandLogo.tsx";
import { Platform } from "../platforms/Platform.tsx";
import { Icon } from "../shell/Icon.tsx";
import { Logo } from "../shell/Logo.tsx";
import { DemoButtons } from "./DemoButtons.tsx";
import { EXAMPLES } from "./examples.ts";
import { Flow } from "./Flow.tsx";
import { MiniCall } from "./MiniCall.tsx";

type Props = {
  info: AppInfo | null;
  me: Me | null;
  problem: string | null; // the backend can't be reached
  tryDemo: (company: string) => Promise<void>;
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
        <nav aria-label="On this page">
          <a href="#flow">How it works</a>
          <a href="#systems">Your systems</a>
          <a href="#questions">Questions</a>
        </nav>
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
            <ul className="works-with" aria-label="Works with">
              {EXAMPLES.map(({ service, name }) => (
                <li key={service}>
                  <BrandLogo service={service} />
                  {name}
                </li>
              ))}
            </ul>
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

        <section className="flow-band" id="flow" aria-labelledby="flow-title">
          <h2 id="flow-title">Follow a call through the system</h2>
          <p>
            Choose what the customer calls about. The AI only writes proposals. Between it and your systems stand
            our own checks, and you.
          </p>
          <Flow />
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

        <section className="more" aria-labelledby="more-title">
          <h2 id="more-title">It works by your rules</h2>
          <ul>
            <Tile title="The right rule at the right moment" picture={<Rule />}>
              “Can I send it back?” Your own policy appears, word for word, with the answer worked out for this
              order.
            </Tile>
            <Tile title="One click gets it done" picture={<OneClick />}>
              Cancel an order, or switch an internet line back on, without leaving the call. It always asks you a
              second time.
            </Tile>
            <Tile title="Your forms, not ours" picture={<NewField />}>
              Add a field and describe it for the AI in one sentence. The next call already uses it.
            </Tile>
          </ul>
        </section>

        <section className="systems" id="systems" aria-labelledby="systems-title">
          <div>
            <h2 id="systems-title">It lands where your team already works</h2>
            <p>
              Customers and orders come from Shopify. Approved forms become tickets in HubSpot or Zoho Desk. Each
              company connects its own on one page, and the keys are saved encrypted.
            </p>
          </div>
          <ul>
            {EXAMPLES.map((example) => (
              <li key={example.service}>
                <p className="preview-head">
                  <BrandLogo service={example.service} />
                  <strong>{example.name}</strong>
                </p>
                <Platform preview={example} />
              </li>
            ))}
          </ul>
          <p className="small">
            Drawings with made-up data. Click on a ticket or an order to open it. The names and logos belong to
            their companies, and none of them has anything to do with this project.
          </p>
        </section>

        <section className="never">
          <h2>What it never does</h2>
          <ul>
            <li>
              <strong>It never talks to the customer.</strong> It doesn't tell you what to say, either.
            </li>
            <li>
              <strong>It never does anything on its own.</strong> It proposes. Saving a form or cancelling an
              order takes your click.
            </li>
            <li>
              <strong>It never keeps the sound.</strong> Only the written conversation is stored.
            </li>
          </ul>
        </section>

        <section className="questions" id="questions" aria-labelledby="questions-title">
          <h2 id="questions-title">Questions</h2>
          <div>
            <Question title="Which language can the customer speak?">
              The sample calls are in Hinglish, the mix of Hindi and English that many people in India use on the
              phone. The forms and notes are written in English, and each value shows the customer's own words.
            </Question>
            <Question title="Which AI is behind it?">
              Google's Gemini reads the conversation and writes the proposals. What it writes is checked by our own
              code first: were those words really said, is that a real date, does this product exist?
            </Question>
            <Question title="What if the AI is wrong, or doesn't answer?">
              You correct the field like any other. Without the AI, the app still shows who is calling and why, and
              you fill in the form by hand.
            </Question>
            <Question title="Can I try it with my own company?">
              Not in the demo. There you get a made-up company of your own for 24 hours, and you can change its
              forms and rules. Nobody else sees that, and afterwards it is deleted. A team with an account connects
              its own Shopify, HubSpot or Zoho Desk.
            </Question>
            <Question title="Is it only for online shops?">
              No. The same app runs a shop for home appliances and an internet provider. Only their settings differ:
              what customers own, which forms there are, and which rules apply.
            </Question>
          </div>
        </section>

        <section className="end">
          <h2>Take a call yourself</h2>
          <p>It takes about three minutes. Turn your sound on, and somebody will ring.</p>
          {start}
        </section>
      </main>
      <footer>
        <p>
          A learning project. The companies and their customers are made up, and the systems behind them are
          test accounts. The voices are computer voices.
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
        <DemoButtons samples={info.samples} busy={busy} onStart={(key) => run(() => tryDemo(key))} />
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

type TileProps = { title: string; picture: ReactNode; children: string };

const Tile = ({ title, picture, children }: TileProps) => (
  <li>
    <div className="tile-picture" aria-hidden="true">
      {picture}
    </div>
    <h3>{title}</h3>
    <p>{children}</p>
  </li>
);

/** The browser's own way to fold a text. It works with the keyboard, and the search on the page finds it. */
const Question = ({ title, children }: { title: string; children: string }) => (
  <details name="questions">
    <summary>{title}</summary>
    <p>{children}</p>
  </details>
);

const Rule = () => (
  <div className="card">
    <strong>Returns within 10 days</strong>
    <span className="rule-answer">
      <Icon name="check" />
      Can go back
    </span>
    <span className="small">Delivered 3 days ago</span>
  </div>
);

const OneClick = () => (
  <div className="card one-click">
    <span className="first">Cancel order</span>
    <span className="second">Yes, cancel and refund ₹2,999</span>
  </div>
);

const NewField = () => (
  <div className="card">
    <span className="small">New field, described for the AI</span>
    <span className="typed">Colour the customer prefers</span>
    <div className="value">
      <span>Colour</span>
      <strong>Red</strong>
    </div>
  </div>
);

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
