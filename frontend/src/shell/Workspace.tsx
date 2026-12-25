// The app for somebody who is signed in: the menu on the left, one page next to it, and the call.
//
// The live connection and the phone's sound belong here and not to the call page. So the phone keeps
// ringing, and the conversation goes on, while you look something up on another page.

import { type ReactNode, useEffect, useState } from "react";
import {
  answer,
  type AppInfo,
  type Call,
  type Company,
  end,
  getCompany,
  type Me,
  session,
  signOut,
} from "../api/backend.ts";
import { type Connection, useLiveCall } from "../api/live.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { callerName, CallScreen } from "../call/CallScreen.tsx";
import { CompanyContext, useCompany } from "../company.ts";
import { ConnectionsPage } from "../connections/ConnectionsPage.tsx";
import { CustomerPage, CustomersPage } from "../customers/CustomersPage.tsx";
import { HomePage } from "../home/HomePage.tsx";
import { PastCallPage, PastCallsPage } from "../past/PastCallsPage.tsx";
import { AccountPage } from "../people/AccountPage.tsx";
import { TeamPage } from "../people/TeamPage.tsx";
import { link, navigate, usePath } from "../router.ts";
import { SimulatedPhone } from "../sandbox/SimulatedPhone.tsx";
import { usePhoneLine } from "../sandbox/usePhoneLine.ts";
import { SettingsPage } from "../settings/SettingsPage.tsx";
import { Icon, type IconName } from "./Icon.tsx";
import { Logo } from "./Logo.tsx";
import { Mishap } from "./Mishap.tsx";
import { Palette } from "./Palette.tsx";
import { SHORTCUTS, useShortcuts } from "./shortcuts.ts";
import { applyTheme, savedTheme } from "./theme.ts";
import { Tour, tourDone } from "./Tour.tsx";
import { Window } from "./Window.tsx";

const PAGES: { path: string; name: string; icon: IconName; for?: "admins" | "editors" }[] = [
  { path: "/", name: "Home", icon: "home" },
  { path: "/call", name: "Phone", icon: "phone" },
  { path: "/calls", name: "Past calls", icon: "calls" },
  { path: "/customers", name: "Customers", icon: "customers" },
  { path: "/settings", name: "Settings", icon: "settings", for: "editors" },
  { path: "/connections", name: "Connections", icon: "plug", for: "admins" },
  { path: "/team", name: "Team", icon: "team", for: "admins" },
];

type Props = { me: Me; info: AppInfo; onChanged: (me: Me) => void };

export function Workspace(props: Props) {
  const { call, connection } = useLiveCall();
  // Loaded again for every call, because an admin may have changed the forms since the last one.
  const { data, problem, reload } = useLoaded(getCompany, call?.id ?? "no call");
  const [saved, setSaved] = useState<Company | null>(null);
  // Whichever is newer: what was loaded, or what this person has just saved.
  const company = saved && data && saved.version > data.version ? saved : data;
  if (!company) return problem && <p role="alert">{problem}</p>;
  return (
    <CompanyContext value={company}>
      <Pages {...props} call={call} connection={connection} onSaved={setSaved} onConnected={reload} />
    </CompanyContext>
  );
}

type PagesProps = Props & {
  call: Call | null;
  connection: Connection;
  onSaved: (company: Company) => void;
  onConnected: () => void;
};

function Pages({ me, info, onChanged, call, connection, onSaved, onConnected }: PagesProps) {
  const path = usePath();
  const { profile, may_change } = useCompany();
  const line = usePhoneLine(call, info.sandbox);
  const [open, setOpen] = useState<"phone" | "search" | "help" | null>(null);
  const [touring, setTouring] = useState(() => me.role === "visitor" && !tourDone(me));
  const [theme, setTheme] = useState(savedTheme);
  useEffect(() => applyTheme(theme), [theme]);
  useShortcuts();

  const onCall = call !== null && call.status !== "ended";
  const news = call ? `${NEWS[call.status]}: ${callerName(call)}` : "";
  const pages = PAGES.filter(
    (page) => !page.for || (page.for === "admins" ? me.role === "admin" : may_change),
  );
  const here = pages.find((page) => page.path === `/${path.split("/")[1]}`);

  // The browser tab shows who is ringing, even while the person is looking at another tab.
  useEffect(() => {
    document.title = onCall ? news : `${here?.name ?? "Account"} · Call Copilot`;
  }, [onCall, news, here]);

  async function leave() {
    await signOut();
    navigate("/");
    session.onLost();
  }

  const phone = info.sandbox && (
    <SimulatedPhone
      call={call}
      onRinging={() => {
        setOpen(null);
        navigate("/call");
      }}
    />
  );

  return (
    <div className="workspace">
      <nav className="menu" aria-label="Pages">
        <a {...link("/about")} className="logo-link" title="What is this?">
          <Logo />
        </a>
        <p className="company">
          {profile.name}
          {me.role === "visitor" && <span>Demo with made-up data</span>}
        </p>
        <ul>
          {pages.map(({ path: to, name, icon }) => (
            <li key={to}>
              <a {...link(to)} aria-current={here?.path === to ? "page" : undefined}>
                <Icon name={icon} />
                {name}
                {to === "/call" && onCall && <span className={`dot ${call.status}`} />}
              </a>
            </li>
          ))}
        </ul>
        <button type="button" className="find" data-key="search" onClick={() => setOpen("search")}>
          <Icon name="search" />
          <span>Search</span>
          <kbd>Ctrl K</kbd>
        </button>
        {info.sandbox && (
          <button type="button" className="simulate" data-tour="simulate" onClick={() => setOpen("phone")}>
            <Icon name="phone" />
            <span>Get a call</span>
          </button>
        )}
        <div className="you">
          <a {...link("/account")} aria-current={path === "/account" ? "page" : undefined}>
            <Icon name="person" />
            {me.role === "visitor" ? "Your demo" : me.name}
          </a>
          <button type="button" onClick={() => void leave()}>
            {me.role === "visitor" ? "Leave the demo" : "Sign out"}
          </button>
        </div>
        {/* Never seen. The ? key looks for a button to click, see shortcuts.ts. */}
        <button type="button" hidden data-key="help" onClick={() => setOpen("help")}>
          Keyboard shortcuts
        </button>
      </nav>

      <main>
        {/* Not visible. Screen readers read it aloud whenever its text changes. */}
        <output className="for-screen-readers">{news}</output>
        <ConnectionLine connection={connection} />
        {touring && info.sandbox && (
          <Tour me={me} call={call} path={path} onClose={() => setTouring(false)} />
        )}
        {onCall && path !== "/call" && !touring && <CallStrip call={call} />}
        {/* The key: after a mishap, the other pages still work. */}
        <Mishap key={here?.path ?? path}>
          {path === "/" ? (
            // A new key when a call is over: what you just saved belongs on this page.
            <HomePage key={`${call?.id} ${call?.summary?.status}`} me={me} />
          ) : path === "/call" ? (
            call ? (
              <CallScreen
                key={call.id}
                call={call}
                line={info.sandbox ? line : null}
                onNext={info.sandbox ? () => setOpen("phone") : null}
              />
            ) : (
              <Waiting>{phone}</Waiting>
            )
          ) : path === "/calls" ? (
            <PastCallsPage />
          ) : path.startsWith("/calls/") ? (
            <PastCallPage key={path} id={path.slice("/calls/".length)} />
          ) : path === "/customers" ? (
            <CustomersPage />
          ) : path.startsWith("/customers/") ? (
            <CustomerPage key={path} id={Number(path.slice("/customers/".length))} />
          ) : path === "/settings" && may_change ? (
            <SettingsPage onSaved={onSaved} />
          ) : path === "/connections" && me.role === "admin" ? (
            <ConnectionsPage onChanged={onConnected} />
          ) : path === "/team" && me.role === "admin" ? (
            <TeamPage me={me} />
          ) : path === "/account" ? (
            <AccountPage
              me={me}
              onChanged={onChanged}
              theme={theme}
              setTheme={setTheme}
              onLeave={() => void leave()}
              onTour={info.sandbox ? () => setTouring(true) : null}
            />
          ) : (
            <NotFound />
          )}
        </Mishap>
      </main>

      {open === "phone" && (
        <Window title="Who should call you?" onClose={() => setOpen(null)}>
          {phone}
        </Window>
      )}
      {open === "search" && (
        <Palette
          pages={pages}
          onClose={() => setOpen(null)}
          commands={[
            ...(info.sandbox
              ? [
                  { name: "Get a call", run: () => setOpen("phone") },
                  { name: "Show me around", run: () => setTouring(true) },
                ]
              : []),
            { name: "Keyboard shortcuts", run: () => setOpen("help") },
            { name: "Light look", run: () => setTheme("light") },
            { name: "Dark look", run: () => setTheme("dark") },
            { name: me.role === "visitor" ? "Leave the demo" : "Sign out", run: () => void leave() },
          ]}
        />
      )}
      {open === "help" && (
        <Window title="Keyboard shortcuts" onClose={() => setOpen(null)}>
          <dl className="shortcuts">
            {SHORTCUTS.map(({ keys, does }) => (
              <div key={keys}>
                <dt>
                  <kbd>{keys}</kbd>
                </dt>
                <dd>{does}</dd>
              </div>
            ))}
          </dl>
        </Window>
      )}
    </div>
  );
}

const NEWS: Record<Call["status"], string> = {
  ringing: "Ringing",
  active: "On call",
  ended: "Call ended",
};

/** Only there when something is wrong. A sign that all is well would just be one more thing to read. */
function ConnectionLine({ connection }: { connection: Connection }) {
  if (connection !== "lost") return null;
  return (
    <p className="lost" role="alert">
      Not connected, so this page may be out of date. Check that the backend and its database are running.
      Trying again…
    </p>
  );
}

/** The call, while you are on another page. */
function CallStrip({ call }: { call: Call }) {
  const { busy, problem, run } = useAction();
  const reason = call.likely_reasons[0]?.title;
  return (
    <section className={`strip ${call.status}`} aria-label="Current call">
      <p>
        <strong>{callerName(call)}</strong> {call.status === "ringing" ? "is calling" : "is on the phone"}
        {reason && <span> · {reason}</span>}
      </p>
      {problem && <p role="alert">{problem}</p>}
      {call.status === "ringing" ? (
        <>
          <button
            type="button"
            className="go"
            data-key="answer"
            disabled={busy}
            onClick={() =>
              run(async () => {
                await answer(call.id);
                navigate("/call");
              })
            }
          >
            Answer
          </button>
          <button type="button" data-key="hang-up" disabled={busy} onClick={() => run(() => end(call.id))}>
            Decline
          </button>
        </>
      ) : (
        <button type="button" onClick={() => navigate("/call")}>
          Back to the call
        </button>
      )}
    </section>
  );
}

function Waiting({ children }: { children: ReactNode }) {
  return (
    <div className="page waiting">
      <h1>Waiting for a call</h1>
      <p className="lead">
        When the phone rings, you see who it is and why they probably call, before you say hello.
      </p>
      {children}
    </div>
  );
}

function NotFound() {
  return (
    <div className="page">
      <h1>There is nothing here</h1>
      <p className="lead">The address may be old, or have a typing mistake in it.</p>
      <button type="button" className="main" onClick={() => navigate("/")}>
        Go to Home
      </button>
    </div>
  );
}
