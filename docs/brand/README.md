# BlueDamLab identity

![BlueDamLab banner](bluedamlab.svg)

**Name** — BlueDamLab, pronounced “blue dam lab.” Blue refers to the defenders who keep services running. Dam evokes the beaver mascot and the challenge of controlling access while letting legitimate work flow. Lab is where learners test their decisions. This is an independent personal project.

**Descriptor** — Cloud Defense Lab

**Tagline** — Practice the fix. Prove the service still works.

**One sentence** — BlueDamLab is an open-source AWS defense lab where learners repair IAM permissions and S3 data, preserve evidence and check that legitimate operations still work.

**Short description** — Which S3 version should dispatch trust after two conflicting saves? Can you remove an unintended permission while both desks keep working? BlueDamLab turns those questions into two solo investigations. Follow synthetic records, make a repair and inspect a score for each outcome. Run locally with Python or use dedicated roles in an AWS training account. Deterministic checks cover the repair, evidence and normal service behavior.

## Demo Labs positioning

**Suggested title** — BlueDamLab — Can Dispatch Still Read the Right File After an S3 Recovery?

**Audience** — Cloud operators, incident responders and instructors who want to practice a repair and check its effect on service users.

**Demo premise** — Ask a visitor which of two post-approval saves first changed the destination. Compare all three versions to the signed receipt. Restore the right file, then show which checks changed from 50 to 100 in a recorded AWS run. Ask what would happen if an original version were lost.

**Offline option** — Run the same exercise locally with Python. Label simulated results and real AWS records separately. Use a redacted report when showing previous runs.

## Visual assets

- [Beaver symbol](../../web/public/mark.svg) for the app, favicon and square avatars.
- [Wide banner](bluedamlab.svg) for the README and presentation cover. Keep the aspect ratio and clear space around the mark.
- Pine `#102E31`, sky blue `#79CDFF` and ivory `#FFF9E9`. Use sky blue on pine and pine on light backgrounds. The app uses Public Sans.
- [Project overview and demonstration results](../overview.md).

Write **BlueDamLab** as one word in public copy. Use `bluedamlab` for new public asset names. Preserve the existing `cloud-defense-lab` directory and package name, `CDL-` training roles, configuration names, grade record identifiers and synthetic fixture bytes. They allow existing learners to resume their work.

