const SHORT = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"];
const FULL = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];
const TITLE = [
  "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
];

export const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
export const MONTHS = TITLE;

export function parseISO(iso: string): Date {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function toISO(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, "0");
  const date = String(day.getDate()).padStart(2, "0");
  return `${day.getFullYear()}-${month}-${date}`;
}

export function formatStamp(iso: string): string {
  const day = new Date(iso);
  if (Number.isNaN(day.getTime())) return iso;
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow",
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(day);
}

export function formatRu(iso: string): string {
  const day = parseISO(iso);
  return `${day.getDate()} ${FULL[day.getMonth()]} ${day.getFullYear()}`;
}

export function formatMonth(iso: string): string {
  const day = parseISO(iso);
  return `${TITLE[day.getMonth()]} ${day.getFullYear()}`;
}

export function monthLabel(iso: string): string {
  const day = parseISO(iso);
  return `${SHORT[day.getMonth()]} ${String(day.getFullYear()).slice(2)}`;
}

export function compact(value: number): string {
  const abs = Math.abs(value);
  const format = (number: number, digits: number) =>
    new Intl.NumberFormat("ru-RU", { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(number);
  if (abs >= 1_000_000) return `${format(value / 1_000_000, 2)} млн`;
  if (abs >= 1_000) return `${format(value / 1_000, 1)} тыс.`;
  return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(value);
}

export function metric(value: number | null, digits = 2): string {
  if (value === null || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(value);
}

export function percent(value: number | null): string {
  if (value === null || Number.isNaN(value)) return "—";
  return `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1, minimumFractionDigits: 1 }).format(value)} %`;
}

export function cell(value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  if (typeof value === "number") {
    return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 4 }).format(value);
  }
  return String(value);
}

export function clampDate(value: string, min: string): string {
  return value < min ? min : value;
}
