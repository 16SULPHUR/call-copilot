// Conditions about what a customer has, such as "Delivered, in the last 10 days".
//
// The backend checks them, not the AI. Whether ten days have passed is arithmetic, so it is always right.

import type { Condition, Profile } from "../api/backend.ts";
import { replaced, without } from "./change.ts";

const DAYS: Partial<Record<Condition["how"], string>> = {
  last_days: "is at most this many days ago",
  longer_ago: "is more than this many days ago",
  next_days: "is at most this many days ahead",
};
const ABOUT_DAY: Partial<Record<Condition["how"], string>> = {
  ...DAYS,
  passed: "has passed",
  ahead: "is today or later",
  known: "is known",
};
const ABOUT_TEXT: Partial<Record<Condition["how"], string>> = {
  is: "is",
  is_not: "is not",
  known: "is known",
};

type Props = {
  profile: Profile;
  /** Facts of one item, such as a warranty, make no sense for something about the whole order. */
  wholeOrder?: boolean;
  conditions: Condition[];
  onChange: (conditions: Condition[]) => void;
};

export function Conditions({ profile: { things }, wholeOrder = false, conditions, onChange }: Props) {
  const facts = [
    { name: "status", label: "Status", type: "text" },
    { name: "started_on", label: things.started, type: "date" },
    ...things.facts.filter((fact) => !wholeOrder || !fact.of_item),
  ];
  const isDay = (name: string) => facts.find((fact) => fact.name === name)?.type === "date";
  const set = (index: number, some: Partial<Condition>) => {
    const old = conditions[index];
    if (old) onChange(replaced(conditions, index, { ...old, ...some }));
  };
  return (
    <>
      {conditions.map((condition, index) => (
        // A condition has no name, so its place is all that tells it apart.
        // oxlint-disable-next-line react/no-array-index-key
        <div key={index} className="condition">
          <select
            aria-label={`Condition ${index + 1}: about what`}
            value={condition.fact}
            onChange={(event) => {
              const fact = event.target.value;
              set(index, { fact, how: isDay(fact) ? "passed" : "is", values: [], days: null });
            }}
          >
            {facts.map((fact) => (
              <option key={fact.name} value={fact.name}>
                {fact.label}
              </option>
            ))}
          </select>
          <select
            aria-label={`Condition ${index + 1}: what has to be true`}
            value={condition.how}
            onChange={(event) => {
              const how = event.target.value as Condition["how"];
              set(index, { how, days: DAYS[how] ? (condition.days ?? 10) : null });
            }}
          >
            {Object.entries(isDay(condition.fact) ? ABOUT_DAY : ABOUT_TEXT).map(([how, text]) => (
              <option key={how} value={how}>
                {text}
              </option>
            ))}
          </select>
          {DAYS[condition.how] && (
            <input
              type="number"
              min={0}
              max={3650}
              aria-label={`Condition ${index + 1}: days`}
              value={condition.days ?? ""}
              onChange={(event) =>
                set(index, { days: event.target.value === "" ? null : Number(event.target.value) })
              }
            />
          )}
          {(condition.how === "is" || condition.how === "is_not") &&
            (condition.fact === "status" ? (
              <span className="choices">
                {things.states.map(({ value, label }) => (
                  <label key={value} className="check">
                    <input
                      type="checkbox"
                      checked={condition.values.includes(value)}
                      onChange={(event) =>
                        set(index, {
                          values: event.target.checked
                            ? [...condition.values, value]
                            : condition.values.filter((one) => one !== value),
                        })
                      }
                    />
                    {label}
                  </label>
                ))}
              </span>
            ) : (
              <input
                aria-label={`Condition ${index + 1}: text`}
                value={condition.values[0] ?? ""}
                onChange={(event) =>
                  set(index, { values: event.target.value ? [event.target.value] : [] })
                }
              />
            ))}
          <button
            type="button"
            className="quiet"
            aria-label={`Remove condition ${index + 1}`}
            onClick={() => onChange(without(conditions, index))}
          >
            Remove
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={() => onChange([...conditions, { fact: "status", how: "is", values: [], days: null }])}
      >
        Add a condition
      </button>
    </>
  );
}
