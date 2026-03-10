#!/bin/bash
set -e

KAFKA_HOST="${KAFKA_HOST:-kafka:9092}"
KAFKA_BIN="/opt/kafka/bin"

echo "Waiting for Kafka..."
until $KAFKA_BIN/kafka-topics.sh --bootstrap-server "$KAFKA_HOST" --list > /dev/null 2>&1; do
  echo "  not ready yet, retrying..."
  sleep 3
done
echo "Kafka is ready."

create_topic() {
  local topic=$1
  local partitions=${2:-3}
  local replication=${3:-1}

  if $KAFKA_BIN/kafka-topics.sh --bootstrap-server "$KAFKA_HOST" --list | grep -q "^${topic}$"; then
    echo "Topic '$topic' already exists."
  else
    $KAFKA_BIN/kafka-topics.sh --bootstrap-server "$KAFKA_HOST" \
      --create --topic "$topic" \
      --partitions "$partitions" \
      --replication-factor "$replication"
    echo "Created: $topic (partitions=$partitions, replication=$replication)"
  fi
}

create_topic "parsed_news" 3 1
create_topic "risk_scores" 3 1

echo "All topics ready."