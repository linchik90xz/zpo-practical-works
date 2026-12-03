#!/bin/sh
set -eu

topics=/opt/kafka/bin/kafka-topics.sh
"$topics" --bootstrap-server kafka:29092 --create --if-not-exists \
  --topic orders --partitions 3 --replication-factor 1
for topic in notifications errors; do
  "$topics" --bootstrap-server kafka:29092 --create --if-not-exists \
    --topic "$topic" --partitions 1 --replication-factor 1
done
"$topics" --bootstrap-server kafka:29092 --describe
