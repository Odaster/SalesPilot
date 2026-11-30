import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import { MONTHS, WEEKDAYS, formatRu, monthLabel, parseISO, toISO } from "./format";

export function LineChart({
  categories,
  name,
  values,
  unit,
  zoom = false,
  tall = false,
}: {
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  zoom?: boolean;
  tall?: boolean;
}) {
  return <Chart kind="line" categories={categories} name={name} values={values} unit={unit} zoom={zoom} tall={tall} />;
}

export function BarChart({
  categories,
  name,
  values,
  unit,
  onSelect,
}: {
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  onSelect?: (index: number) => void;
}) {
  return <Chart kind="bar" categories={categories} name={name} values={values} unit={unit} onSelect={onSelect} />;
}

function Chart({
  kind,
  categories,
  name,
  values,
  unit,
  zoom = false,
  tall = false,
  onSelect,
}: {
  kind: "line" | "bar";
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  zoom?: boolean;
  tall?: boolean;
  onSelect?: (index: number) => void;
}) {
  const node = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!node.current) return;
    const chart = echarts.init(node.current);
    const series = {
      name,
      type: kind,
      data: values,
      smooth: kind === "line",
      showSymbol: values.length <= 18,
    };
    chart.setOption({
      color: ["#1d4e89"],
      tooltip: { trigger: "axis", valueFormatter: (value: number) => `${formatNumber(value)} ${unit}` },
      legend: { bottom: 0, textStyle: { color: "#5c6570" } },
      toolbox: zoom
        ? { right: 8, feature: { dataZoom: { yAxisIndex: "none", title: { zoom: "Приблизить", back: "Назад" } }, restore: { title: "Весь ряд" } } }
        : undefined,
      dataZoom: zoom
        ? [
            { type: "inside", xAxisIndex: 0 },
            { type: "slider", xAxisIndex: 0, height: 18, bottom: 28 },
          ]
        : undefined,
      grid: { left: 56, right: 16, top: zoom ? 36 : 16, bottom: zoom ? 78 : 48 },
      xAxis: { type: "category", name: kind === "bar" ? "Ряд" : "Месяц", data: categories, axisLabel: { color: "#5c6570" } },
      yAxis: { type: "value", name: unit, axisLabel: { color: "#5c6570" }, nameTextStyle: { color: "#5c6570" } },
      series: [series],
    });
    if (onSelect) {
      chart.on("click", (params) => {
        if (typeof params.dataIndex === "number") onSelect(params.dataIndex);
      });
    }
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [categories, kind, name, onSelect, unit, values, zoom]);
  return <div className={tall ? "chart chart-tall" : "chart"} ref={node} />;
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format(value);
}

export function axisLabels(months: string[]): string[] {
  return months.map(monthLabel);
}

export function PeriodPicker({
  start,
  end,
  min,
  onChange,
}: {
  start: string;
  end: string;
  min: string;
  onChange: (start: string, end: string) => void;
}) {
  const initial = parseISO(start < min ? min : start);
  const minDate = parseISO(min);
  const minIndex = minDate.getFullYear() * 12 + minDate.getMonth();
  const maxIndex = 2028 * 12 + 11;
  const [open, setOpen] = useState(false);
  const [phase, setPhase] = useState<"start" | "end">("start");
  const [cursorYear, setCursorYear] = useState(initial.getFullYear());
  const [cursorMonth, setCursorMonth] = useState(initial.getMonth());
  const [notice, setNotice] = useState("");
  const cursorIndex = cursorYear * 12 + cursorMonth;
  const years = [];
  for (let year = minDate.getFullYear(); year <= 2028; year += 1) years.push(year);

  function goTo(index: number) {
    const next = Math.min(maxIndex, Math.max(minIndex, index));
    setCursorYear(Math.floor(next / 12));
    setCursorMonth(next % 12);
  }

  function pick(day: string) {
    if (day < min) {
      setNotice(`Раньше ${formatRu(min)} выбрать нельзя: в выбранном источнике нет более ранних записей.`);
      return;
    }
    setNotice("");
    if (phase === "start") {
      onChange(day, day);
      setPhase("end");
      return;
    }
    const from = day < start ? day : start;
    const to = day < start ? start : day;
    onChange(from, to);
    setPhase("start");
    setOpen(false);
  }

  const cells = buildMonth(cursorYear, cursorMonth);

  return (
    <div className="stack">
      <div className="picker">
        <button type="button" className={open ? "picker-button open" : "picker-button"} onClick={() => setOpen((value) => !value)}>
          <span>
            {formatRu(start)} — {formatRu(end)}
          </span>
        </button>
        {open && (
          <div className="calendar">
            <div className="stack">
              <div className="row">
                <button type="button" className="btn ghost" disabled={cursorIndex <= minIndex} onClick={() => goTo(cursorIndex - 1)}>
                  Прошлый
                </button>
                <select value={cursorMonth} onChange={(event) => goTo(cursorYear * 12 + Number(event.target.value))}>
                  {MONTHS.map((label, index) => (
                    <option key={label} value={index}>
                      {label}
                    </option>
                  ))}
                </select>
                <select value={cursorYear} onChange={(event) => goTo(Number(event.target.value) * 12 + cursorMonth)}>
                  {years.map((year) => (
                    <option key={year} value={year}>
                      {year}
                    </option>
                  ))}
                </select>
                <button type="button" className="btn ghost" disabled={cursorIndex >= maxIndex} onClick={() => goTo(cursorIndex + 1)}>
                  Следующий
                </button>
              </div>
              <p className="small">{phase === "start" ? "Выберите начало периода" : "Выберите конец периода"}</p>
              <div className="days">
                {WEEKDAYS.map((name) => (
                  <span key={name}>{name}</span>
                ))}
                {cells.map((cell) => {
                  const disabled = cell.iso < min;
                  const edge = cell.iso === start || cell.iso === end;
                  const inside = cell.iso > start && cell.iso < end;
                  const className = [edge ? "edge" : "", inside ? "inside" : "", cell.outside ? "outside" : ""].filter(Boolean).join(" ");
                  return (
                    <button key={cell.iso} type="button" disabled={disabled} className={className} onClick={() => pick(cell.iso)}>
                      {cell.day}
                    </button>
                  );
                })}
              </div>
              <p className="small">Первая доступная дата: {formatRu(min)}. Более ранние дни закрыты.</p>
            </div>
          </div>
        )}
      </div>
      {notice && (
        <div className="callout warn">
          <strong>Дата недоступна</strong>
          {notice}
        </div>
      )}
    </div>
  );
}

function buildMonth(year: number, month: number): { iso: string; day: number; outside: boolean }[] {
  const first = new Date(year, month, 1);
  const lead = (first.getDay() + 6) % 7;
  const start = new Date(year, month, 1 - lead);
  const cells = [];
  for (let index = 0; index < 42; index += 1) {
    const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + index);
    cells.push({ iso: toISO(day), day: day.getDate(), outside: day.getMonth() !== month });
  }
  return cells;
}
