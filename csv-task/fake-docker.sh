#!/bin/sh
# Stands in for `docker` in csv-task.test.mjs. Never starts a container.
[ -n "$FAKE_DOCKER_STDERR" ] && echo "$FAKE_DOCKER_STDERR" >&2
exit "${FAKE_DOCKER_EXIT:-0}"
