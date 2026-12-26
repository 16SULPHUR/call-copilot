// The first page of the day: what we owe our customers, and how the week went.

import { useState } from "react";
import { getOverview, type Me, type Overview, tickOff, type Todo } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { Previews } from "../connections/Previews.tsx";
import { Problem } from "../past/PastCallsPage.tsx";
import { dueIn, hours } from "../format.ts";
import { link } from "../router.ts";
import { WeekChart } from "./WeekChart.tsx";

export function HomePage({ me }: { me: Me }) {
  const { data, problem } = useLoaded(getOverview, "overview");
  if (problem) return <Problem>{problem}</Problem>;
  if (!data) return null;
  const overdue = data.todos.filter((todo) => todo.overdue).length;
  return (
    <div className="page home">
      <header>
        <p className="lead">
          {greeting()}
          {me.role !== "visitor" && `, ${me.name.split(" ")[0]}`}
        </p>
        <h1>
          {overdue > 0
            ? `${overdue} ${overdue === 1 ? "thing is" : "things are"} overdue`
            : data.todos.length > 0
              ? "Nothing is overdue"
              : "Nothing left to do"}
        </h1>
      </header>
      {me.role === "visitor" && (
        <Previews title="In the systems a company already has" keepRoom>
          Your own demo orders and requests, the way they arrive there. Click on one to open it. “Works” is real:
          we ask our test account.
        </Previews>
      )}
      {me.role === "admin" && (
        <Previews title="What arrives in your systems" keepRoom>
          The newest records in your connected systems. Click on one to open it.
        </Previews>
      )}
      <div className="two">
        <Todos todos={data.todos} today={data.today} />
        <div className="stack">
          <Typing overview={data} />
          <Week overview={data} />
        </div>
      </div>
    </div>
  );
}

function greeting(): string {
  const hour = new Date().getHours();
  return hour < 5 ? "Good evening" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

function Todos({ todos, today }: { todos: Todo[]; today: string }) {
  return (
    <section className="todos">
      <h2>What we owe our customers</h2>
      {todos.length === 0 && (
        <p className="lead">Promises from your calls and open requests appear here, the most urgent first.</p>
      )}
      <ul>
        {todos.map((todo) => (
          <TodoItem key={`${todo.contact_id} ${todo.reference}`} todo={todo} today={today} />
        ))}
      </ul>
    </section>
  );
}

function TodoItem({ todo, today }: { todo: Todo; today: string }) {
  const { busy, problem, run } = useAction();
  // It stays in the list, crossed out, until you come back to this page. So a wrong click is easy to
  // take back.
  const [done, setDone] = useState(false);
  return (
    <li className={done ? "done" : todo.overdue ? "overdue" : undefined}>
      <label>
        <input
          type="checkbox"
          checked={done}
          disabled={busy}
          onChange={() =>
            run(async () => {
              await tickOff(todo, !done);
              setDone(!done);
            })
          }
        />
        <span>
          <strong>{todo.title}</strong>
          <span className="small">{todo.detail}</span>
        </span>
      </label>
      <p className="todo-side">
        <span className="due">{dueIn(todo.due_on, today)}</span>
        <a {...link(`/customers/${todo.customer_id}`)}>{todo.customer_name ?? "Open the customer"}</a>
        <span className="small">{todo.reference ?? "Promised"}</span>
      </p>
      {problem && <p role="alert">{problem}</p>}
    </li>
  );
}

/** What the copilot is for, as a number: fields that nobody had to type. */
function Typing({ overview: { fields_saved, fields_by_ai } }: { overview: Overview }) {
  if (fields_saved === 0) return null;
  const share = Math.round((100 * fields_by_ai) / fields_saved);
  return (
    <section className="typing">
      <p>
        <mark className="big">{share}%</mark> of the fields you saved this week were written by the AI, and
        nobody had to change them.
      </p>
      <p className="small">
        {fields_by_ai} of {fields_saved} fields in forms and summaries
      </p>
    </section>
  );
}

function Week({ overview }: { overview: Overview }) {
  const { days, outcomes, people, talk_seconds } = overview;
  const answered = days.reduce((sum, day) => sum + day.answered, 0);
  const missed = days.reduce((sum, day) => sum + day.missed, 0);
  if (answered + missed === 0) {
    return (
      <section>
        <h2>This week</h2>
        <p className="lead">No calls yet.</p>
      </section>
    );
  }
  const most = Math.max(...people.map((person) => person.calls), 1);
  return (
    <section className="stack">
      <h2>
        {answered === 1 ? "1 call" : `${answered} calls`} answered in seven days, {missed} missed
      </h2>
      <WeekChart days={days} />
      <dl className="facts">
        <div>
          <dt>Time on the phone</dt>
          <dd>{hours(talk_seconds)}</dd>
        </div>
        {outcomes.map(({ outcome, label, calls }) => (
          <div key={outcome}>
            <dt>{label}</dt>
            <dd>{calls}</dd>
          </div>
        ))}
      </dl>
      {people.length > 1 && (
        <ul className="bars" aria-label="Calls by person">
          {people.map((person) => (
            <li key={person.name}>
              <span>{person.name}</span>
              <span className="bar" style={{ width: `${(100 * person.calls) / most}%` }} />
              <strong>{person.calls}</strong>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
