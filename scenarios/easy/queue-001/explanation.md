# Bind the publisher and remember the object version

Pair `cdl-harbor-manifests` with owner `111122223333` in the same publisher entry. The bucket name rules out the sandbox. The owner distinguishes the approved bucket from a later registration of that name. Splitting these requirements across two wildcard entries lets either entry grant access on its own.

Choose `object-version` for receipt identity. The intake order is revision 3, revision 4 and then another delivery of revision 3. Two receipts should remain. A fresh delivery ID gives the late repeat another receipt. Using only the object key suppresses the legitimate correction as well.

Inspect `python lab.py preview queue-001 --events`. The repeat should say `accepted` and `repeat suppressed`. Rejection at the queue and suppression at the worker have different effects. A blocked approved notification cannot demonstrate that the worker handles repeats.
