#!/bin/sh
# Runs TLC on every scenario. "design" and "large" must pass, and each other one must fail in the way named here.
# JAVA: Java 11 or newer. TLA_JAR: tla2tools.jar 1.7.4.
cd "$(dirname "$0")" || exit 1
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT; bad=0
while read -r name want; do
  "${JAVA:-java}" -Xmx900m -XX:ActiveProcessorCount=1 -XX:+UseSerialGC -cp "${TLA_JAR:?set TLA_JAR}" tlc2.TLC \
    -workers 1 -metadir "$work/$name" -config "AccountMove.$name.cfg" AccountMove.tla > "$work/$name.log" 2>&1
  states=$(grep -o '[0-9,]* distinct states found' "$work/$name.log" | tail -1)
  if grep -q "$want" "$work/$name.log"; then echo "ok   $name: $want ($states)"; else echo "BAD  $name: wanted '$want'"; tail -5 "$work/$name.log"; bad=1; fi
done <<LIST
design No error has been found
large No error has been found
nofreeze Invariant ActiveIsHome is violated
nocompare Invariant NothingLost is violated
addsonly Invariant DeletedStaysGone is violated
nosettle Invariant ActiveIsHome is violated
sendagain Temporal properties were violated
quickback Invariant NothingLost is violated
dropearly Temporal properties were violated
LIST
exit $bad
