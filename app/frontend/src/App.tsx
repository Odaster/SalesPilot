import { FormEvent, useEffect, useState } from "react";
import { ApiError, Meta, Source, User, api } from "./api";
import { AccessPage, DataPage, ForecastPage, OverviewPage, SqlPage, TrainPage } from "./pages";

const SCREENS: Record<User["role"], { id: string; label: string }[]> = {
  sales: [
    { id: "overview", label: "Обзор" },
    { id: "forecast", label: "Прогноз" },
    { id: "data", label: "Таблицы" },
  ],
  admin: [
    { id: "overview", label: "Обзор" },
    { id: "data", label: "Данные" },
    { id: "forecast", label: "Прогноз" },
  ],
  superadmin: [
    { id: "overview", label: "Обзор" },
    { id: "data", label: "Данные" },
    { id: "sql", label: "SQL" },
    { id: "train", label: "Обучение" },
    { id: "forecast", label: "Прогноз" },
    { id: "access", label: "Права" },
  ],
};

const ACCOUNTS = ["owner@company.local", "analyst@company.local", "planner@company.local", "warehouse@company.local"];

export type Selection = {
  sources: Record<"sales" | "requests" | "production" | "rates", Source>;
  forecastStart: string;
  forecastEnd: string;
  factMonths: 3 | 6 | 12;
  nomenclature: string;
};

const DEFAULT_SELECTION: Selection = {
  sources: { sales: "asufp", requests: "asufp", production: "asufp", rates: "asufp" },
  forecastStart: "2026-12-01",
  forecastEnd: "2027-02-28",
  factMonths: 6,
  nomenclature: "",
};

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [screen, setScreen] = useState("overview");
  const [selection, setSelection] = useState<Selection>(loadSelection);

  useEffect(() => {
    api<Meta>("/api/meta")
      .then((value) => {
        setMeta(value);
        setUser(value.user);
      })
      .catch((error: ApiError) => {
        if (error.status === 401) setUser(null);
        else setUser(null);
      });
  }, []);

  useEffect(() => {
    localStorage.setItem("salespilot-selection", JSON.stringify(selection));
  }, [selection]);

  if (user === undefined) return <main className="app">Загрузка…</main>;
  if (!user || !meta) return <Login onSuccess={(value) => { setUser(value.user); setMeta(value); setScreen("overview"); }} />;

  const nav = SCREENS[user.role];
  const current = nav.some((item) => item.id === screen) ? screen : "overview";

  return (
    <main className="app stack">
      <div>
        <h1>SalesPilot</h1>
        <p className="muted">Прогноз продаж, заявок и производства. На экране всегда один источник: 1С или АСУФП.</p>
      </div>
      <div className="callout">
        <strong>{user.login}</strong>
        {user.role_label}. Пароль проверяет домен компании. Роль хранится в PostgreSQL, контейнер salespilot-postgres. В этой локальной сборке вход открыт активной учётной записи из базы, без пароля.
      </div>
      <div className="row">
        <button type="button" className="btn" onClick={async () => { await api("/api/logout", { method: "POST" }); setUser(null); setMeta(null); }}>
          Выйти
        </button>
      </div>
      <div className="work">
        <nav className="nav">
          {nav.map((item) => (
            <button key={item.id} type="button" className={current === item.id ? "pill active" : "pill"} onClick={() => setScreen(item.id)}>
              {item.label}
            </button>
          ))}
        </nav>
        <section className="stack">
          {current === "overview" && <OverviewPage selection={selection} setSelection={setSelection} />}
          {current === "forecast" && <ForecastPage selection={selection} setSelection={setSelection} />}
          {current === "data" && <DataPage meta={meta} selection={selection} setSelection={setSelection} />}
          {current === "sql" && <SqlPage />}
          {current === "train" && <TrainPage selection={selection} setSelection={setSelection} />}
          {current === "access" && <AccessPage roles={meta.roles} />}
        </section>
      </div>
    </main>
  );
}

function Login({ onSuccess }: { onSuccess: (meta: Meta) => void }) {
  const [login, setLogin] = useState("owner@company.local");
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/login", { method: "POST", body: JSON.stringify({ login }) });
      onSuccess(await api<Meta>("/api/meta"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось войти");
    }
  }

  return (
    <main className="app">
      <form className="login-card stack" onSubmit={submit}>
        <h1>SalesPilot</h1>
        <p className="muted">
          Вход по доменной учётной записи. Пароль в SalesPilot не хранится. Локально достаточно логина, который суперадмин включил в базе salespilot.
        </p>
        <label className="field">
          <span className="small">Учётная запись</span>
          <input value={login} onChange={(event) => setLogin(event.target.value)} placeholder="user@company.local" />
        </label>
        <div className="row">
          {ACCOUNTS.map((account) => (
            <button key={account} type="button" className={login === account ? "pill active" : "pill"} onClick={() => setLogin(account)}>
              {account}
            </button>
          ))}
        </div>
        {error && <div className="callout warn">{error}</div>}
        <button className="btn primary" type="submit">Войти</button>
      </form>
    </main>
  );
}

function loadSelection(): Selection {
  try {
    const raw = localStorage.getItem("salespilot-selection");
    if (!raw) return DEFAULT_SELECTION;
    const parsed = JSON.parse(raw) as Selection;
    if (!parsed.sources || !parsed.forecastStart) return DEFAULT_SELECTION;
    return { ...DEFAULT_SELECTION, ...parsed, sources: { ...DEFAULT_SELECTION.sources, ...parsed.sources } };
  } catch {
    return DEFAULT_SELECTION;
  }
}
