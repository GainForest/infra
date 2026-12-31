---------------------------- MODULE AccountMove ----------------------------
(***************************************************************************)
(* One account moves from the old server to the new one, and back if asked *)
(* (../DESIGN.md, "The order for one account").                            *)
(*                                                                         *)
(* People keep adding and deleting while it moves. An app may still know   *)
(* the old address, so a send can reach either server; a server takes it   *)
(* only while the account is switched on there. The public directory       *)
(* (PLC) says which server is the account's home. A change sent to it can  *)
(* arrive late or never, and the mover cannot tell which until it looks.   *)
(* The mover may stop between any two steps and go on later.               *)
(*                                                                         *)
(* Each constant that is TRUE is a rule of the plan. Turning one off gives *)
(* the scenario in which TLC finds what goes wrong without it.             *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS
  Files,        \* what people add while the account moves
  Before,       \* what was in the account before
  MaxDeletes,   \* how many of them people delete
  MaxShort,     \* how often a copy leaves something out
  MaxLost,      \* how often a change to the directory never arrives
  FreezeFirst,  \* the old account is switched off before the last copy
  Compare,      \* both copies are compared before the directory changes
  CarryDeletes, \* the last copy also takes away what was deleted
  SettleFirst,  \* a sent change is voided before the move is called off
  HeedStop,     \* once called off, the change is not sent again
  CopyBack,     \* going back copies what was added on the new server
  KeepOld       \* the old copy stays until the move is closed

Servers == {"old", "new"}
Other(s) == IF s = "old" THEN "new" ELSE "old"

VARIABLES
  home,    \* the server the directory names
  on,      \* on[s]: the account is switched on at server s
  has,     \* has[s]: what server s holds
  kept,    \* the old server still has its copy
  to,      \* the server the account should end on
  phase,   \* where the mover is
  sent,    \* a change on its way to the directory, or "none"
  made, saved, gone,  \* added by people, told "saved", deleted
  asked,   \* somebody asked to go back
  closed,  \* the move was closed: no way back is promised after this
  deletes, short, lost

vars == <<home, on, has, kept, to, phase, sent, made, saved, gone, asked,
          closed, deletes, short, lost>>
people == <<made, saved, gone, deletes>>
counts == <<short, lost>>

Init ==
  /\ home = "old" /\ to = "new"
  /\ on = [s \in Servers |-> s = "old"]
  /\ has = [s \in Servers |-> IF s = "old" THEN Before ELSE {}]
  /\ kept = TRUE /\ phase = "rest" /\ sent = "none"
  /\ made = Before /\ saved = Before /\ gone = {}
  /\ asked = FALSE /\ closed = FALSE
  /\ deletes = 0 /\ short = 0 /\ lost = 0

(* --- people --------------------------------------------------------- *)

Make(f) ==
  /\ f \notin made
  /\ made' = made \cup {f}
  /\ UNCHANGED <<home, on, has, kept, to, phase, sent, saved, gone, asked, closed, deletes, counts>>

(* A phone keeps the file until a server says it has it. *)
Send(f, s) ==
  /\ f \in made \ saved /\ on[s]
  /\ has' = [has EXCEPT ![s] = @ \cup {f}]
  /\ saved' = saved \cup {f}
  /\ UNCHANGED <<home, on, kept, to, phase, sent, made, gone, asked, closed, deletes, counts>>

Delete(f, s) ==
  /\ deletes < MaxDeletes /\ on[s] /\ f \in has[s] \cap saved
  /\ has' = [has EXCEPT ![s] = @ \ {f}]
  /\ gone' = gone \cup {f}
  /\ deletes' = deletes + 1
  /\ UNCHANGED <<home, on, kept, to, phase, sent, made, saved, asked, closed, counts>>

AskBack ==
  /\ ~asked /\ ~closed /\ (phase # "rest" \/ home = "new")
  /\ asked' = TRUE
  /\ UNCHANGED <<home, on, has, kept, to, phase, sent, people, closed, counts>>

(* --- the mover ------------------------------------------------------ *)

Start ==
  /\ phase = "rest" /\ home # to /\ (to = "old" => kept)
  /\ phase' = "copying"
  /\ UNCHANGED <<home, on, has, kept, to, sent, people, asked, closed, counts>>

(* The first copy, made while people go on using the old server. *)
CopyOne(f) ==
  /\ phase = "copying" /\ (to = "old" => CopyBack)
  /\ f \in has[home] \ has[to]
  /\ has' = [has EXCEPT ![to] = @ \cup {f}]
  /\ UNCHANGED <<home, on, kept, to, phase, sent, people, asked, closed, counts>>

Freeze ==
  /\ phase = "copying"
  /\ on' = IF FreezeFirst THEN [on EXCEPT ![home] = FALSE] ELSE on
  /\ phase' = "frozen"
  /\ UNCHANGED <<home, has, kept, to, sent, people, asked, closed, counts>>

Copied(missing) ==
  LET whole == has[home] \ missing
  IN  IF CarryDeletes THEN whole ELSE has[to] \cup whole

LastCopy ==
  /\ phase = "frozen"
  /\ \/ /\ has' = [has EXCEPT ![to] = IF to = "old" /\ ~CopyBack THEN @ ELSE Copied({})]
        /\ UNCHANGED short
     \/ /\ short < MaxShort
        /\ \E f \in has[home] : has' = [has EXCEPT ![to] = Copied({f}) \ {f}]
        /\ short' = short + 1
  /\ phase' = "copied"
  /\ UNCHANGED <<home, on, kept, to, sent, people, asked, closed, lost>>

(* What deleting left behind counts as a difference, unless the plan only adds. *)
Same == IF CarryDeletes THEN has[to] = has[home] ELSE has[home] \subseteq has[to]

Check ==
  /\ phase = "copied"
  /\ phase' = IF ~Compare \/ (to = "old" /\ ~CopyBack) \/ Same THEN "checked" ELSE "frozen"
  /\ UNCHANGED <<home, on, has, kept, to, sent, people, asked, closed, counts>>

(* The same signed change may be sent again; it can take effect only once. *)
Publish ==
  /\ phase \in {"checked", "sent"} /\ home # to /\ sent = "none"
  /\ (HeedStop => ~(asked /\ to = "new"))
  /\ sent' = to /\ phase' = "sent"
  /\ UNCHANGED <<home, on, has, kept, to, people, asked, closed, counts>>

Arrive ==
  /\ sent # "none"
  /\ home' = sent /\ sent' = "none"
  /\ UNCHANGED <<on, has, kept, to, phase, people, asked, closed, counts>>

Lose ==
  /\ sent # "none" /\ lost < MaxLost
  /\ sent' = "none" /\ lost' = lost + 1
  /\ UNCHANGED <<home, on, has, kept, to, phase, people, asked, closed, short>>

SwitchOn ==
  /\ phase = "sent" /\ home = to
  /\ on' = [on EXCEPT ![to] = TRUE, ![Other(to)] = FALSE]
  /\ phase' = "rest"
  /\ UNCHANGED <<home, has, kept, to, sent, people, asked, closed, counts>>

(* Another change on the same place in the directory's log: the first one can never take effect after it. *)
Void ==
  /\ SettleFirst /\ asked /\ to = "new" /\ phase = "sent" /\ home = "old"
  /\ sent' = "none" /\ phase' = "checked"
  /\ UNCHANGED <<home, on, has, kept, to, people, asked, closed, counts>>

CallOff ==
  /\ asked /\ to = "new" /\ home = "old"
  /\ phase \in {"copying", "frozen", "copied", "checked"} \cup (IF SettleFirst THEN {} ELSE {"sent"})
  /\ on' = [on EXCEPT !["old"] = TRUE]
  /\ to' = "old" /\ phase' = "rest"
  /\ UNCHANGED <<home, has, kept, sent, people, asked, closed, counts>>

TurnBack ==
  /\ asked /\ phase = "rest" /\ home = "new" /\ to = "new"
  /\ to' = "old"
  /\ UNCHANGED <<home, on, has, kept, phase, sent, people, asked, closed, counts>>

Close ==
  /\ phase = "rest" /\ home = "new" /\ to = "new" /\ ~asked
  /\ closed' = TRUE
  /\ UNCHANGED <<home, on, has, kept, to, phase, sent, people, asked, counts>>

DropOld ==
  /\ kept /\ home = "new" /\ phase = "rest" /\ (KeepOld => closed)
  /\ kept' = FALSE /\ has' = [has EXCEPT !["old"] = {}]
  /\ UNCHANGED <<home, on, to, phase, sent, people, asked, closed, counts>>

Mover ==
  \/ Start \/ Freeze \/ LastCopy \/ Check \/ Publish \/ SwitchOn
  \/ Void \/ CallOff \/ TurnBack

Next ==
  \/ \E f \in Files : Make(f)
  \/ \E f \in Files \cup Before, s \in Servers : Send(f, s) \/ Delete(f, s)
  \/ \E f \in Files \cup Before : CopyOne(f)
  \/ Mover \/ AskBack \/ Arrive \/ Lose \/ Close \/ DropOld

Fairness ==
  /\ WF_vars(Start) /\ WF_vars(Freeze) /\ WF_vars(LastCopy) /\ WF_vars(Check)
  /\ WF_vars(Publish) /\ WF_vars(SwitchOn) /\ WF_vars(Void \/ CallOff)
  /\ WF_vars(TurnBack) /\ WF_vars(Arrive)
  /\ \A f \in Files : WF_vars(\E s \in Servers : Send(f, s))

Spec == Init /\ [][Next]_vars /\ Fairness

(* --- what must hold -------------------------------------------------- *)

TypeOK ==
  /\ home \in Servers /\ to \in Servers /\ sent \in Servers \cup {"none"}
  /\ on \in [Servers -> BOOLEAN] /\ has \in [Servers -> SUBSET (Files \cup Before)]
  /\ phase \in {"rest", "copying", "frozen", "copied", "checked", "sent"}

(* Never two active homes. *)
OneActive == ~(on["old"] /\ on["new"])

(* The server that takes uploads is the one the directory names. *)
ActiveIsHome == \A s \in Servers : on[s] => home = s

(* What people were told is saved is at the account's home, always. *)
NothingLost == (saved \ gone) \subseteq has[home]

(* What people deleted does not come back. *)
DeletedStaysGone == gone \cap has[home] = {}

(* Every upload is taken in the end, whatever the move does. *)
EveryUploadLands == \A f \in Files : (f \in made) ~> (f \in saved)

(* Asked before the move is closed, the account ends back on the old server. *)
WayBack == asked ~> (home = "old" /\ on["old"] /\ phase = "rest")

(* The account is never left switched off. *)
NeverStuck == []<>(on["old"] \/ on["new"])
=============================================================================
