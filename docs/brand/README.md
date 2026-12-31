# BlueDamLab identity

![BlueDamLab banner](bluedamlab.svg)

**Name** — BlueDamLab, pronounced “blue dam lab.” Blue refers to the defenders who keep services running. Dam evokes the beaver mascot and the challenge of controlling access while letting legitimate work flow. Lab is where learners test their decisions. This is an independent personal project.

**Descriptor** — Cloud Defense Lab

**Tagline** — Practice the fix. Prove the service still works.

**One sentence** — BlueDamLab is an open-source AWS defense lab where you can practice repairing permissions, restoring files, closing audit gaps and narrowing backup key access on your own.

**Short description** — Can dispatch trust the restored file? Can the backup team read the next part without opening another desk’s data? BlueDamLab offers four solo investigations in IAM, S3, CloudTrail and KMS. Follow fictional evidence, make a repair and check which jobs still work. Compare two saved results to see what changed, even when the score stays the same. All four run offline. IAM and S3 also support dedicated roles in a training account.

## Demo Labs positioning

**Suggested title** — BlueDamLab — Can Dispatch Still Read the Right File After an S3 Recovery?

**Audience** — Cloud operators, incident responders and instructors who want to practice a repair and check its effect on service users.

**Demo premise** — Ask a visitor which of two post-approval saves first changed the destination. Compare all three versions to the signed receipt. Restore the right file, then show which checks changed from 50 to 100 in a recorded AWS run. Ask what would happen if an original version were lost.

**Offline option** — Use the [comparison worksheet](../demo.md#compare-two-repairs-with-the-same-score) to ask a visitor why two different repairs earn the same score. Show local simulations and recorded AWS outcomes separately. Keep account details out of shared reports.

## Visual assets

- [Beaver symbol](../../web/public/mark.svg) for the app, favicon and square avatars.
- [Wide banner](bluedamlab.svg) for the README and presentation cover. Keep the aspect ratio and clear space around the mark.
- Pine `#102E31`, sky blue `#79CDFF` and ivory `#FFF9E9`. Use sky blue on pine and pine on light backgrounds. The app uses Public Sans.
- [Project overview and demonstration results](../overview.md).

Write **BlueDamLab** as one word in public copy. Use `bluedamlab` for new public asset names. Preserve the existing `cloud-defense-lab` directory and package name, `CDL-` training roles, configuration names, grade record identifiers and synthetic fixture bytes. They allow existing learners to resume their work.

