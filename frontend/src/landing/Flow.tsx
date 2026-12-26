// The way of one call through the whole system, as a picture that moves. You choose what the call is
// about, and watch where each piece goes. A click on a step stops there.
//
// The stories are made up, but each one is something that the real app does.

import { type ReactNode, useRef, useState } from "react";
import { BrandLogo } from "../platforms/BrandLogo.tsx";
import { Icon } from "../shell/Icon.tsx";
import { useSteps } from "./useSteps.ts";

type System = "shopify" | "hubspot" | "zoho" | "own";

type Story = {
  tab: string;
  who: string;
  known: string; // what we know before anybody says hello
  lookup: string;
  said: string;
  english: string;
  field: string;
  value: string;
  check: string;
  checked: string;
  press: string;
  decide: string;
  to: System;
  arrived: string;
  end: string;
};

const NAMES: Record<System, string> = {
  shopify: "Shopify",
  hubspot: "HubSpot",
  zoho: "Zoho Desk",
  own: "Customer list",
};

const STORIES: Story[] = [
  {
    tab: "A late delivery",
    who: "Sunita Rao",
    known: "Order is 4 days late",
    lookup: "Shopify knows the number. It is Sunita Rao, and her mixer grinder is four days late.",
    said: "Das din ho gaye, abhi tak nahi aaya.",
    english: "It has been ten days, and it still isn't here.",
    field: "Topic",
    value: "Late delivery",
    check: "She really said that",
    checked: "Were those words said? Is “Late delivery” one of the topics on the form? Then you may see it.",
    press: "Approve",
    decide: "You read the form, change what you like, and press Approve. Before that, nothing leaves the app.",
    to: "hubspot",
    arrived: "Complaint: Late delivery",
    end: "It arrives in HubSpot as a ticket, in the list your colleagues already work with.",
  },
  {
    tab: "Cancel an order",
    who: "Anil Mehta",
    known: "Induction cooktop, placed",
    lookup: "Shopify knows the number. It is Anil Mehta, and his induction cooktop hasn't been shipped yet.",
    said: "Order cancel kar dijiye, ab nahi chahiye.",
    english: "Please cancel the order, I don't need it any more.",
    field: "Your rule",
    value: "Cancelling an order",
    check: "Not shipped: can be cancelled",
    checked: "Your rule says: free until it is shipped. The order is looked up, so nobody has to guess.",
    press: "Cancel order",
    decide: "You press Cancel order, and confirm it a second time. The AI can't press either of them.",
    to: "shopify",
    arrived: "Order cancelled, money back",
    end: "Shopify cancels the order and returns the money.",
  },
  {
    tab: "The internet is down",
    who: "Neha Kulkarni",
    known: "No signal since yesterday",
    lookup: "The customer list knows the number. It is Neha Kulkarni, and her line lost its signal yesterday.",
    said: "Kal se internet bilkul nahi chal raha.",
    english: "The internet hasn't worked at all since yesterday.",
    field: "What is wrong",
    value: "Nothing works",
    check: "She really said that",
    checked: "Were those words said? Is “Nothing works” one of the choices on the form? Then you may see it.",
    press: "Approve",
    decide: "You read the form, change what you like, and press Approve. Before that, nothing leaves the app.",
    to: "zoho",
    arrived: "Fault: Nothing works",
    end: "It arrives in Zoho Desk as a ticket. Another company, another system, the same copilot.",
  },
];

// What the steps are called, for reading the code below: LOOKUP is step 0, and so on.
const [LOOKUP, TALK, WRITE, CHECK, DECIDE, ARRIVE] = [0, 1, 2, 3, 4, 5];
const STEPS = ["It rings", "You talk", "The AI writes", "Our code checks", "You decide", "It arrives"];

export function Flow() {
  const [story, setStory] = useState<Story>(STORIES[0]!);
  const figure = useRef<HTMLElement>(null);
  const { step, setStep, playing, setPlaying } = useSteps(figure, {
    count: STEPS.length,
    ms: 3200,
    first: 0,
    last: STEPS.length - 1,
  });
  const store: System = story.to === "zoho" ? "own" : "shopify";
  const systems: System[] = [store, "hubspot", "zoho"];
  const texts = [
    story.lookup,
    `“${story.said}” ${story.english}`,
    `Gemini reads along and proposes: ${story.field}, ${story.value}. The words it used are marked.`,
    story.checked,
    story.decide,
    story.end,
  ];
  // "on" is lit right now. "past" stays readable, because it has happened.
  const at = (...steps: number[]) => (steps.includes(step) ? "on" : step > Math.max(...steps) ? "past" : "");

  return (
    <figure className="flow" ref={figure}>
      <div className="flow-tabs">
        {STORIES.map((one) => (
          <button
            key={one.tab}
            type="button"
            aria-pressed={one === story}
            onClick={() => {
              setStory(one);
              if (playing) setStep(0);
            }}
          >
            {one.tab}
          </button>
        ))}
        <button
          type="button"
          className="flow-play"
          aria-label={playing ? "Pause the flow" : "Play the flow"}
          onClick={() => setPlaying(!playing)}
        >
          <Icon name={playing ? "pause" : "play"} />
        </button>
      </div>

      {/* The picture says the same as the steps below it, which a screen reader does read. */}
      <div className="flow-stage" aria-hidden="true">
        <Wires step={step} to={systems.indexOf(story.to)} />
        <div className={`flow-people ${at(LOOKUP, TALK)}`}>
          <p className="flow-person">
            <Icon name="phone" />
            <strong>{story.who}</strong>
          </p>
          <p className={`flow-bubble ${step >= TALK ? "shown" : ""}`}>{story.said}</p>
          <p className="flow-person you">
            <Icon name="person" />
            <strong>You</strong>
          </p>
        </div>
        <div className={`flow-copilot ${at(LOOKUP, TALK, WRITE, CHECK)}`}>
          <strong>Copilot</strong>
          <Slot label="Who is calling" lit={step === LOOKUP} filled>
            {story.known}
          </Slot>
          <Slot label={story.field} lit={step === WRITE} filled={step >= WRITE} byAi>
            {story.value}
          </Slot>
          <Slot label="Checked" lit={step === CHECK} filled={step >= CHECK}>
            {story.check}
          </Slot>
        </div>
        <div className={`flow-you ${at(DECIDE)}`}>
          <span>{story.press}</span>
        </div>
        <ul className="flow-systems">
          {systems.map((system) => {
            const arrives = system === story.to && step === ARRIVE;
            const asked = system === store && step === LOOKUP;
            return (
              <li key={system} className={arrives || asked ? "on" : ""}>
                {system === "own" ? <Icon name="customers" /> : <BrandLogo service={system} />}
                <strong>{NAMES[system]}</strong>
                {arrives && <span className="flow-slip">{story.arrived}</span>}
              </li>
            );
          })}
        </ul>
      </div>

      <ol className="flow-steps">
        {STEPS.map((title, index) => (
          <li key={title}>
            <button
              type="button"
              aria-current={index === step ? "step" : undefined}
              onClick={() => {
                setPlaying(false);
                setStep(index);
              }}
            >
              <span className={index === step && playing ? "flow-time" : ""} />
              {title}
            </button>
          </li>
        ))}
      </ol>
      <figcaption>
        {/* All texts lie on top of each other, so the page doesn't jump when a longer one comes. */}
        {texts.map((text, index) => (
          <span key={STEPS[index]} className={index === step ? "shown" : ""} aria-hidden={index !== step}>
            {text}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

type SlotProps = { label: string; lit: boolean; filled: boolean; byAi?: boolean; children: ReactNode };

const Slot = ({ label, lit, filled, byAi, children }: SlotProps) => (
  <p className={`flow-slot ${lit ? "lit" : ""} ${filled ? "filled" : ""} ${byAi ? "ai" : ""}`}>
    <span>{label}</span>
    <b>{filled ? children : "\u00a0"}</b>
  </p>
);

// The lines between the boxes, on a picture of 1000 by 400 that is stretched over the stage. The boxes
// have their places in styles/flow.css, in percent of the same stage.
const ROWS = [62, 200, 338]; // the middle of each system

function Wires({ step, to }: { step: number; to: number }) {
  const wire = (on: boolean, back?: boolean) => `wire ${on ? "on" : ""} ${back ? "back" : ""}`;
  return (
    <svg className="flow-wires" viewBox="0 0 1000 400" preserveAspectRatio="none">
      <path className={wire(step === TALK || step === WRITE)} d="M215 200H285" />
      <path className={wire(step === LOOKUP, true)} d="M555 62H810" />
      <path className={wire(step === DECIDE)} d="M555 200H630" />
      {ROWS.map((y, index) => (
        <path
          key={y}
          className={wire(step === ARRIVE && index === to)}
          d={`M745 200C785 200 770 ${y} 810 ${y}`}
        />
      ))}
    </svg>
  );
}
