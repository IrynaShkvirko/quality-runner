import { Markdown } from './components/Markdown';
import { sentence, sentences } from './sentences';
import type { Plan } from './testPlan';

export function TestPlanView({ plan }: { plan: Plan }) {
  return (
    <div className="plan">
      {plan.title && <h2>{plan.title}</h2>}
      <dl>
        {plan.rows.map((row) => (
          <div key={row.title} className="plan-row">
            <dt>{row.title}</dt>
            <dd>
              {row.rules.length ? (
                <ul className="plan-rules">
                  {row.rules.map(({ rule, risk }) => (
                    <li key={rule}>
                      <Markdown>{sentence(rule)}</Markdown>
                      {risk && (
                        <span className="bug-severity" data-severity={risk.toLowerCase()}>
                          {sentence(risk.toLowerCase())}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <Markdown>{sentences(row.body)}</Markdown>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
