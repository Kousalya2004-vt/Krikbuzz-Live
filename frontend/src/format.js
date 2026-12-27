/** Time helpers shared by the match list, home and reminders pages. */

export function formatWhen(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const dayKey = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diffDays = Math.round((dayKey(d) - dayKey(now)) / 86400000);
  const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  let day;
  if (diffDays === 0) day = "Today";
  else if (diffDays === 1) day = "Tomorrow";
  else if (diffDays === -1) day = "Yesterday";
  else if (diffDays > 1 && diffDays < 7) day = d.toLocaleDateString([], { weekday: "long" });
  else day = d.toLocaleDateString([], { day: "numeric", month: "short" });
  return `${day} • ${time}`;
}

export function startsSoon(iso, windowMinutes = 10) {
  if (!iso) return false;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return false;
  const diff = d.getTime() - Date.now();
  return diff <= windowMinutes * 60 * 1000 && diff > -60 * 60 * 1000;
}
