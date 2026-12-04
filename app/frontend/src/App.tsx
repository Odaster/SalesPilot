import { FormEvent, useEffect, useRef, useState } from "react";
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
    { id: "forecast", label: "Прогноз" },
    { id: "data", label: "Данные" },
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
  factStart: string;
  factEnd: string;
  trainStart: string;
  trainEnd: string;
  nomenclature: string;
  model: string;
};

const DEFAULT_SELECTION: Selection = {
  sources: { sales: "asufp", requests: "asufp", production: "asufp", rates: "asufp" },
  forecastStart: "2026-12-01",
  forecastEnd: "2027-02-28",
  factStart: "2026-01-01",
  factEnd: "2026-12-01",
  trainStart: "2018-01-01",
  trainEnd: "2026-11-30",
  nomenclature: "",
  model: "linear",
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
        <strong>{user.name && user.name !== user.login ? `${user.name} · ${user.login}` : user.login}</strong>
        {user.role_label}. Доменный пароль проверяет Active Directory. Роль хранится в PostgreSQL, контейнер salespilot-postgres. Четыре тестовые учётные записи входят без пароля.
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
  const [login, setLogin] = useState(() => localStorage.getItem("salespilot-login") || "owner@company.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const edited = useRef(false);
  const testAccount = ACCOUNTS.includes(login);

  useEffect(() => {
    const saved = localStorage.getItem("salespilot-login");
    if ((saved && saved !== "owner@company.local") || localStorage.getItem("salespilot-windows-asked")) return;
    localStorage.setItem("salespilot-windows-asked", "1");
    let stop = false;
    fetch("/api/windows-login", { credentials: "include" })
      .then(async (response) => {
        if (!response.ok) return;
        const body = (await response.json()) as { login?: string | null };
        if (stop || edited.current || !body.login) return;
        setLogin(body.login);
        localStorage.setItem("salespilot-login", body.login);
      })
      .catch(() => undefined);
    return () => {
      stop = true;
    };
  }, []);

  function updateLogin(value: string) {
    edited.current = true;
    setLogin(value);
    localStorage.setItem("salespilot-login", value);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/login", { method: "POST", body: JSON.stringify({ login, password }) });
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
          Если браузер отдаёт текущий сеанс Windows, имя учётной записи подставится само. Пароль сверяется с Active Directory и в SalesPilot не хранится. Роль должна быть заранее выдана суперадмином. Четыре тестовые учётные записи ниже входят без пароля.
        </p>
        <label className="field">
          <span className="small">Учётная запись</span>
          <input name="username" autoComplete="username" value={login} onChange={(event) => updateLogin(event.target.value)} placeholder="user@company.local" />
        </label>
        <label className="field">
          <span className="small">Пароль Active Directory</span>
          <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={testAccount ? "Для тестовой учётной записи не нужен" : "Пароль домена"} autoComplete="current-password" />
        </label>
        <div className="row">
          {ACCOUNTS.map((account) => (
            <button key={account} type="button" className={login === account ? "pill active" : "pill"} onClick={() => updateLogin(account)}>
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
    return {
      ...DEFAULT_SELECTION,
      ...parsed,
      factStart: parsed.factStart || DEFAULT_SELECTION.factStart,
      factEnd: parsed.factEnd || DEFAULT_SELECTION.factEnd,
      sources: { ...DEFAULT_SELECTION.sources, ...parsed.sources },
      model: ["linear", "forest", "gbr", "mlp"].includes(parsed.model) ? parsed.model : "linear",
    };
  } catch {
    return DEFAULT_SELECTION;
  }
}
