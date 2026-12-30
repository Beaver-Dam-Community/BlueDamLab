# Verify the output as the publishing role

The starter can write the nightly file. The grader checks the write on disk, but the batch has no read permission for the next operation. The worker's readback fails. The batch also cannot read the restricted report, as required.

Keep the staff rule and the batch write rule. Add a batch rule with effect `allow`, action `read` and folder `output`. The batch can now reopen the file and the restricted report still has no matching allow.

If you allow batch reads on `*`, the output check passes and the restricted-report check fails. The score stays at four. Compare the two individual observations or expand **Event changes from starter.json** to find the read that became possible.

Removing batch writes breaks both publication and verification. The worker cannot verify fresh output if it never published a file. The local model measures permissions across three folders and the contents of the named objects. It does not model S3 object ownership or distinguish two different publishing jobs inside the same folder.
