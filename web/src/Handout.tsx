import { useEffect, useState } from 'react'
import { ArrowLeft, Printer } from 'lucide-react'
import { Brand } from './Brand'
import { Difference, type Pair } from './ReportPair'
import { EvidenceTable, questions, type Worksheet } from './Worksheet'
import './handout.css'

const lessons = {
  's3-003': {
    title: 'The dispatch register',
    context: 'Dispatch reads the current file. Both repairs copied an older version into place. The release ID matches the receipt in both copies.',
    followUp: 'How would you verify both the dispatch read and the preservation of evidence?',
    verification: 'Compare the current file with all four receipt fields. Check that dispatch reads the approved bytes and all three original version IDs still exist.',
  },
  'iam-001': {
    title: 'The extra permission',
    context: 'Only the access owner should update the register. A single active grant is enough to allow the write.',
    followUp: 'Which actions should still work after the extra permission is removed?',
    verification: 'Both desks need status reads. Only the release operator should publish and only the access owner should update the register. Verify all six decisions.',
  },
  'trail-001': {
    title: 'The missing writes',
    context: 'Both writers work in production. Each check uses new records. Compare the writer and operation across batches.',
    followUp: 'How would you check that a wider selector includes future production keys without collecting archive or sandbox activity?',
    verification: 'Check both writers and the reviewer’s read across the full production folder. Verify that management changes remain visible while archive and sandbox operations stay out.',
  },
  'kms-001': {
    title: 'The backup key',
    context: 'Restore needs full and incremental backups. Both carry Desk and Kind. An incremental copy also carries Part. The manifest belongs outside this job.',
    followUp: 'How would you preserve both restores and stop the extra read?',
    verification: 'Require Desk=Dispatch and Kind=backup with Subset. Test a new Part and confirm that the manifest and the other desk stay closed. Check that Writer still seals backups and Exporter stays blocked.',
  },
}
type Incident = keyof typeof lessons
export type Examples = Record<Incident, { card: Worksheet; pair: Pair }>

export function Handout({ examples }: { examples: Examples }) {
  const [explain, setExplain] = useState(false)
  useEffect(() => {
    // Browsers use this title when suggesting a name for a printed PDF.
    document.title = 'BlueDamLab worksheet - ' + (explain ? 'Answers' : 'Questions')
  }, [explain])
  const incidents = Object.keys(lessons) as Incident[]
  return (
    <div className="dashboard handout">
      <header>
        <div className="dashboard-bar">
          <Brand />
          <a className="all-incidents" tabIndex={0} href="/"><ArrowLeft aria-hidden="true" /> Worksheet</a>
        </div>
      </header>
      <main>
        <div className="dashboard-title no-print">
          <h1>Practice handout</h1>
          <p>Four original comparisons. Your predictions and later repairs stay off the page.</p>
          <div className="handout-controls">
            <label>
              <input type="checkbox" checked={explain} onChange={event => setExplain(event.target.checked)} />
              Include explanations
            </label>
            <button className="primary" onClick={() => window.print()}>
              <Printer aria-hidden="true" /> Print all four
            </button>
          </div>
        </div>
        {incidents.map((scenario, i) => {
          const lesson = lessons[scenario]
          const question = questions[scenario]
          const { pair, card } = examples[scenario]
          return (
            <article key={scenario} aria-labelledby={scenario}>
              <div className="handout-id">
                <strong>BlueDamLab · {scenario.toUpperCase()}</strong>
                <span>{explain ? 'Explanation' : 'Practice'} {i + 1} / {incidents.length}</span>
              </div>
              <h2 id={scenario}>{lesson.title}</h2>
              <p>{lesson.context}</p>
              {explain ? (
                <Difference handout result={{ ...pair, prediction: { scenario, sheet: card, choice: null } }} />
              ) : (
                <div className="worksheet-question">
                  <EvidenceTable scenario={scenario} sheet={card} />
                  <h3>{question.prompt}</h3>
                  <ol type="A">{question.choices.map(choice => <li key={choice}>{choice}</li>)}</ol>
                  <h3>Which observation supports your answer?</h3>
                  <div className="handout-lines" aria-hidden="true" />
                </div>
              )}
              <h3>{lesson.followUp}</h3>
              {explain ? <p>{lesson.verification}</p> : <div className="handout-lines" aria-hidden="true" />}
              <div className="handout-footer">
                <strong>Try it offline</strong>
                <p>In a build with worksheet support, run <code>python lab.py demo --worksheet</code> from the project folder.</p>
                <a href="https://github.com/Beaver-Dam-Community/BlueDamLab" target="_blank" rel="noopener noreferrer">
                  github.com/Beaver-Dam-Community/BlueDamLab
                </a>
              </div>
            </article>
          )
        })}
      </main>
    </div>
  )
}
