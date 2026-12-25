// Answered and missed calls for each day of the week, as bars.
//
// It is a real table underneath, only drawn differently. So a screen reader reads out days and numbers,
// where a picture would say nothing.

import type { Overview } from "../api/backend.ts";
import { weekday } from "../format.ts";

export function WeekChart({ days }: { days: Overview["days"] }) {
  const tallest = Math.max(...days.map((day) => day.answered + day.missed), 1);
  const height = (calls: number) => ({ height: `${(100 * calls) / tallest}%` });
  return (
    <table className="week">
      <caption>
        <span className="key answered" /> Answered <span className="key missed" /> Missed
      </caption>
      <thead className="for-screen-readers">
        <tr>
          <th>Day</th>
          <th>Answered</th>
          <th>Missed</th>
        </tr>
      </thead>
      <tbody>
        {days.map(({ day, answered, missed }) => (
          <tr key={day} title={`${weekday(day)}: ${answered} answered, ${missed} missed`}>
            <th scope="row">{weekday(day)}</th>
            <td className="missed" style={height(missed)}>
              <span>{missed}</span>
            </td>
            <td className="answered" style={height(answered)}>
              <span>{answered}</span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
