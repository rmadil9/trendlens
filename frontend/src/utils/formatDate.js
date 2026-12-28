// published_at is a Unix timestamp in seconds. UTC, because the backend writes
// its citation dates in UTC and the two must agree.
export function formatDate(timestamp, { year = false } = {}) {
  return new Date(timestamp * 1000).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: year ? "numeric" : undefined,
    timeZone: "UTC",
  });
}

export function isoDate(timestamp) {
  return new Date(timestamp * 1000).toISOString().slice(0, 10);
}
