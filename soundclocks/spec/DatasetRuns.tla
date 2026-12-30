---- MODULE DatasetRuns ----
(* Dataset.tla with three recordings in two files. OneMachine.cfg is how the job runs; TwoMachines.cfg is what the README forbids. *)
EXTENDS Dataset, TLC
CONSTANTS r1, r2, r3, f1, f2
FileOfModel == (r1 :> f1) @@ (r2 :> f1) @@ (r3 :> f2)
Small == version < 7
Smaller == version < 3
====
