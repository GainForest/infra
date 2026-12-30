------------------------------ MODULE Dataset ------------------------------
(***************************************************************************)
(* The private dataset that lasts beyond the machine (../soundclocks/      *)
(* dataset.py): what a run sends to the Hub, and what it has the Hub       *)
(* forget.                                                                 *)
(*                                                                         *)
(* A file holds what one recorder's recordings of a month came to, and its *)
(* name says its content. The Hub keeps contents (`stored`), apart from    *)
(* the list of files that is shown (`head`) and from the lists before it   *)
(* (`past`). A commit replaces the list at once, and only where the list   *)
(* is still the one the run read. Forgetting deletes the contents that the *)
(* list does not have, and takes them out of `past`; the list has a new    *)
(* version after it only where something was in `past`.                     *)
(*                                                                         *)
(* A run may stop at any moment: a process that is killed, a Hub that is   *)
(* down, an answer that is lost after the Hub did what it was asked. Then  *)
(* nothing of it is remembered, and the next run begins by reading.        *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS
  Recordings,       \* each belongs to one file
  Files,
  FileOf,           \* [Recordings -> Files]
  Machines,
  OneLock,          \* TRUE: two runs never overlap. FALSE: a second machine sends too, against the README
  Most,             \* the most that may leave at once: more is taken for a fault of the index
  MostDeletions,    \* bounds the model
  MostLosses

VARIABLES
  there,            \* the recordings that were not deleted
  gone,             \* those that were
  state,            \* [Machines -> what it worked out: the folder state/]
  head,             \* [Files -> what the file holds; {} is no file]
  version,          \* of the list
  past,             \* contents that earlier versions name
  stored,           \* contents the Hub keeps
  pc,               \* [Machines -> where its run is]
  saw,              \* [Machines -> the recordings the index listed when the run began]
  read,             \* [Machines -> the version and list it read, and the contents it knew to be stored]
  next,             \* [Machines -> the list it wants]
  doomed,           \* [Machines -> contents it asks the Hub to forget]
  lasting,          \* recordings that a finished run left in the dataset
  told,             \* recordings gone before some finished run began: they must be nowhere
  losses

vars == <<there, gone, state, head, version, past, stored, pc, saw, read, next, doomed, lasting, told, losses>>

Content(f, s) == [file |-> f, holds |-> s]
Shown(h) == {Content(f, h[f]) : f \in {g \in Files : h[g] # {}}}
Of(f, s) == {r \in s : FileOf[r] = f}
None == [f \in Files |-> {}]

(* What can be read back now: a file on the list whose content is stored. *)
Readable == UNION {IF Content(f, head[f]) \in stored THEN head[f] ELSE {} : f \in Files}

Init ==
  /\ there = Recordings /\ gone = {}
  /\ state = [m \in Machines |-> {}]
  /\ head = None /\ version = 0 /\ past = {} /\ stored = {}
  /\ pc = [m \in Machines |-> "idle"]
  /\ saw = [m \in Machines |-> {}]
  /\ read = [m \in Machines |-> [version |-> 0, head |-> None, stored |-> {}]]
  /\ next = [m \in Machines |-> None]
  /\ doomed = [m \in Machines |-> {}]
  /\ lasting = {} /\ told = {} /\ losses = 0

(* Somebody deletes a recording, at any moment, also while a run is under way. *)
Delete(r) ==
  /\ r \in there /\ Cardinality(gone) < MostDeletions
  /\ there' = there \ {r} /\ gone' = gone \cup {r}
  /\ lasting' = lasting \ {r}
  /\ UNCHANGED <<state, head, version, past, stored, pc, saw, read, next, doomed, told, losses>>

Begin(m) ==
  /\ pc[m] = "idle" /\ (OneLock => \A n \in Machines : pc[n] = "idle")
  \* The index lists what is there, or by a fault next to nothing.
  /\ \/ saw' = [saw EXCEPT ![m] = there]
     \/ Cardinality(Readable) > Most /\ saw' = [saw EXCEPT ![m] = {}]
  /\ pc' = [pc EXCEPT ![m] = "works"]
  /\ UNCHANGED <<there, gone, state, head, version, past, stored, read, next, doomed, lasting, told, losses>>

(* It works out some of what is new to it. The rest could not be fetched this time. *)
Work(m) ==
  /\ pc[m] = "works"
  /\ \E new \in SUBSET (saw[m] \ state[m]) : state' = [state EXCEPT ![m] = @ \cup new]
  /\ pc' = [pc EXCEPT ![m] = "reads"]
  /\ UNCHANGED <<there, gone, head, version, past, stored, saw, read, next, doomed, lasting, told, losses>>

(* What it wants of a file: what it worked out, and of what the file has already whatever it could not work out itself.
   Where too much would leave at once, nothing leaves. A file whose content is not stored has nothing to add. *)
Had(f) == IF Content(f, head[f]) \in stored THEN head[f] ELSE {}
TooMany(m) == Cardinality(Readable \ saw[m]) > Most
Wanted(m, f) == Of(f, saw[m] \cap (state[m] \cup Had(f))) \cup (IF TooMany(m) THEN Had(f) ELSE {})

Read(m) ==
  /\ pc[m] = "reads"
  /\ read' = [read EXCEPT ![m] = [version |-> version, head |-> head, stored |-> stored]]
  /\ next' = [next EXCEPT ![m] = [f \in Files |-> Wanted(m, f)]]
  /\ pc' = [pc EXCEPT ![m] = "sends"]
  /\ UNCHANGED <<there, gone, state, head, version, past, stored, saw, doomed, lasting, told, losses>>

(* One content is up. It is on no list yet. *)
Send(m) ==
  /\ pc[m] = "sends"
  /\ \E c \in Shown(next[m]) \ stored : stored' = stored \cup {c}
  /\ UNCHANGED <<there, gone, state, head, version, past, pc, saw, read, next, doomed, lasting, told, losses>>

(* The list is replaced, once every content it did not know to be stored was sent. *)
Sent(m) == \A c \in Shown(next[m]) : c \in stored \/ c \in read[m].stored
Commit(m) ==
  /\ pc[m] = "sends" /\ Sent(m)
  /\ IF next[m] = read[m].head
     THEN UNCHANGED <<head, version, past>>
     ELSE /\ version = read[m].version
          /\ head' = next[m] /\ version' = version + 1
          /\ past' = past \cup Shown(head)
  /\ pc' = [pc EXCEPT ![m] = "looks"]
  /\ UNCHANGED <<there, gone, state, stored, saw, read, next, doomed, lasting, told, losses>>

(* It asks what the Hub keeps beyond the list. Where the list is not its own, or a content of it is missing, it forgets nothing. *)
Look(m) ==
  /\ pc[m] = "looks"
  /\ head = next[m] /\ Shown(head) \subseteq stored
  /\ doomed' = [doomed EXCEPT ![m] = stored \ Shown(head)]
  /\ pc' = [pc EXCEPT ![m] = "forgets"]
  /\ UNCHANGED <<there, gone, state, head, version, past, stored, saw, read, next, lasting, told, losses>>

Forget(m) ==
  /\ pc[m] = "forgets"
  /\ stored' = stored \ doomed[m]
  /\ past' = past \ doomed[m]
  /\ version' = IF past \cap doomed[m] # {} THEN version + 1 ELSE version
  /\ pc' = [pc EXCEPT ![m] = "checks"]
  /\ UNCHANGED <<there, gone, state, head, saw, read, next, doomed, lasting, told, losses>>

(* In step: it looked once more, and the Hub keeps the list it wants and nothing else. *)
Finish(m) ==
  /\ pc[m] = "checks"
  /\ head = next[m] /\ stored = Shown(head)
  /\ lasting' = lasting \cup ((UNION {next[m][f] : f \in Files}) \cap there)
  /\ told' = told \cup ((gone \ saw[m]) \ (UNION {next[m][f] : f \in Files}))
  /\ pc' = [pc EXCEPT ![m] = "idle"]
  /\ UNCHANGED <<there, gone, state, head, version, past, stored, saw, read, next, doomed, losses>>

Stop(m) ==
  /\ pc[m] # "idle"
  /\ pc' = [pc EXCEPT ![m] = "idle"]
  /\ UNCHANGED <<there, gone, state, head, version, past, stored, saw, read, next, doomed, lasting, told, losses>>

(* The machine is lost, and its folder with it. *)
Lose(m) ==
  /\ losses < MostLosses /\ pc[m] = "idle"
  /\ state' = [state EXCEPT ![m] = {}] /\ losses' = losses + 1
  /\ UNCHANGED <<there, gone, head, version, past, stored, pc, saw, read, next, doomed, lasting, told>>

(* A new machine takes back what the dataset has. *)
Restore(m) ==
  /\ pc[m] = "idle" /\ (OneLock => \A n \in Machines : pc[n] = "idle")
  /\ state' = [state EXCEPT ![m] = @ \cup Readable]
  /\ UNCHANGED <<there, gone, head, version, past, stored, pc, saw, read, next, doomed, lasting, told, losses>>

Next ==
  \/ \E r \in Recordings : Delete(r)
  \/ \E m \in Machines : Begin(m) \/ Work(m) \/ Read(m) \/ Send(m) \/ Commit(m) \/ Look(m) \/ Forget(m) \/ Finish(m)
                         \/ Stop(m) \/ Lose(m) \/ Restore(m)

Spec == Init /\ [][Next]_vars

----------------------------------------------------------------------------

(* What a finished run left there stays readable for as long as nobody deletes it, whatever fails after it. *)
NothingLost == lasting \subseteq Readable

(* What was deleted before a finished run began is nowhere: not on the list, not in an earlier one, not in a content kept. *)
Forgotten ==
  \A r \in told : /\ \A f \in Files : r \notin head[f]
                  /\ \A c \in stored \cup past : r \notin c.holds

(* The same where two machines send at once, without a lock they share: one may have the Hub forget what the other sent and
   had not listed yet. The list then names a content that is not kept. The machine that sent it still has it, and the next
   run sees the gap, as Had does, and sends it again. So: one machine sends, and a second only restores. *)
NothingGone == lasting \subseteq Readable \cup UNION {state[m] : m \in Machines}

(* What is on the list can be read. *)
NothingHollow == Shown(head) \subseteq stored

=============================================================================
