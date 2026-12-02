import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, BarChart3, Check, ChevronLeft, CircleHelp, Clock3, Moon, Plus, RotateCcw, Sparkles, Trophy, X } from "lucide-react";
import avatarImage from "./fiery-letter-g-edit.png";
import lightFavicon from "./favicon-light.svg";
import darkFavicon from "./favicon-dark.svg";
import Admin from "./Admin";
import { DIFFICULTIES, request, type Difficulty } from "./api";

const QUESTION_TIME_MS = 25_000;

type Question = {
  id: number;
  category: string;
  text: string;
  options: string[];
  correct_answer: string;
  difficulty: Difficulty;
};

type Result = {
  id: number;
  category: string;
  score: number;
  total: number;
  completed_at: string;
  participant_name: string | null;
  difficulty: Difficulty | null;
};

type IdentityPayload = {
  first_name?: string;
  last_name?: string;
  initials?: string;
};

type IdentityDraft = {
  mode: "name" | "initials";
  firstName: string;
  lastName: string;
  initials: string;
};

type Screen = "home" | "quiz" | "results" | "history" | "add-question" | "admin";
type Theme = "light" | "dark";

function readTheme(): Theme {
  try {
    return localStorage.getItem("quizly-theme") === "dark" ? "dark" : "light";
  } catch (error) {
    if (!(error instanceof DOMException)) throw error;
    console.warn("Could not read the saved theme preference.", error);
    return "light";
  }
}

function remainingQuestionTime(startedAt: { wall: number; monotonic: number }): number {
  const elapsed = Math.max(Date.now() - startedAt.wall, performance.now() - startedAt.monotonic);
  return Math.max(0, QUESTION_TIME_MS - elapsed);
}

function App() {
  const [screen, setScreen] = useState<Screen>("home");
  const [categories, setCategories] = useState<string[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [selectedCategory, setSelectedCategory] = useState("All topics");
  const [selectedDifficulty, setSelectedDifficulty] = useState<Difficulty>("Easy");
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [selectedAnswer, setSelectedAnswer] = useState<string>();
  const [result, setResult] = useState<Result>();
  const [history, setHistory] = useState<Result[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingQuestion, setSavingQuestion] = useState(false);
  const [savingIdentity, setSavingIdentity] = useState(false);
  const [error, setError] = useState("");
  const [theme, setTheme] = useState<Theme>(readTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    const favicon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (favicon) favicon.href = theme === "dark" ? darkFavicon : lightFavicon;
    else console.warn("Could not update the favicon: icon link is missing.");
    try {
      localStorage.setItem("quizly-theme", theme);
    } catch (error) {
      if (!(error instanceof DOMException)) throw error;
      console.warn("Could not save the theme preference.", error);
    }
  }, [theme]);

  useEffect(() => {
    Promise.all([request<string[]>("/categories"), request<Result[]>("/quiz/history")])
      .then(([availableCategories, previousResults]) => {
        setCategories(availableCategories);
        setHistory(previousResults);
      })
      .catch((reason: Error) => setError(reason.message))
      .finally(() => setLoading(false));
  }, []);

  const currentQuestion = questions[currentIndex];
  const answeredCount = Object.keys(answers).length;
  const score = useMemo(
    () => questions.reduce((total, question) => total + (answers[question.id] === question.correct_answer ? 1 : 0), 0),
    [answers, questions],
  );

  async function startQuiz(category = selectedCategory) {
    setError("");
    setLoading(true);
    try {
      const params = new URLSearchParams({ difficulty: selectedDifficulty });
      if (category !== "All topics") params.set("category", category);
      const loadedQuestions = await request<Question[]>(`/questions?${params}`);
      setQuestions(loadedQuestions);
      setSelectedCategory(category);
      setCurrentIndex(0);
      setAnswers({});
      setSelectedAnswer(undefined);
      setScreen("quiz");
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function finishQuiz(nextAnswers: Record<number, string>) {
    setLoading(true);
    try {
      const finalResult = await request<Result>("/quiz/submit", {
        method: "POST",
        body: JSON.stringify({ category: selectedCategory, difficulty: selectedDifficulty, answers: nextAnswers, question_ids: questions.map((question) => question.id) }),
      });
      setResult(finalResult);
      setHistory((previous) => [finalResult, ...previous]);
      setScreen("results");
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function saveQuizIdentity(quizId: number, identity: IdentityPayload): Promise<boolean> {
    setError("");
    setSavingIdentity(true);
    try {
      const updatedResult = await request<Result>(`/quiz/${quizId}/identity`, {
        method: "PATCH",
        body: JSON.stringify(identity),
      });
      setResult(updatedResult);
      setHistory((previous) => previous.map((item) => item.id === updatedResult.id ? updatedResult : item));
      return true;
    } catch (reason) {
      setError((reason as Error).message);
      return false;
    } finally {
      setSavingIdentity(false);
    }
  }

  async function addQuestion(question: Omit<Question, "id"> & IdentityPayload): Promise<boolean> {
    setError("");
    setSavingQuestion(true);
    try {
      await request<Question>("/questions", {
        method: "POST",
        body: JSON.stringify(question),
      });
      return true;
    } catch (reason) {
      setError((reason as Error).message);
      return false;
    } finally {
      setSavingQuestion(false);
    }
  }

  function chooseAnswer(answer: string) {
    if (selectedAnswer) return;
    setSelectedAnswer(answer);
    const updatedAnswers = { ...answers, [currentQuestion.id]: answer };
    setAnswers(updatedAnswers);
  }

  function nextQuestion() {
    if (currentIndex === questions.length - 1) {
      void finishQuiz(answers);
      return;
    }
    setCurrentIndex((index) => index + 1);
    setSelectedAnswer(undefined);
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" onClick={() => setScreen("home")} aria-label="Go to home">
          <span className="brand-mark">P</span>
          <span>PopQuizzle</span>
        </button>
        <nav>
          <button className={screen === "home" ? "nav-link active" : "nav-link"} onClick={() => setScreen("home")}>Explore</button>
          <button className={screen === "history" ? "nav-link active" : "nav-link"} onClick={() => setScreen("history")}>My progress</button>
          <button className={screen === "add-question" ? "nav-link active" : "nav-link"} onClick={() => { setError(""); setScreen("add-question"); }}>Add questions</button>
          <button className={screen === "admin" ? "nav-link active" : "nav-link"} onClick={() => { setError(""); setScreen("admin"); }}>Admin</button>
        </nav>
        <div className="header-actions">
          <button
            type="button"
            className="theme-toggle"
            aria-label="Dark mode"
            aria-pressed={theme === "dark"}
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            onClick={() => setTheme((current) => current === "light" ? "dark" : "light")}
          >
            <Moon size={17} aria-hidden="true" />
            <span>Dark mode</span>
          </button>
          <img className="avatar" src={avatarImage} alt="Fiery letter G" />
        </div>
      </header>

      <main>
        {error && <div className="error-banner"><CircleHelp size={18} /> {error}<button onClick={() => setError("")}><X size={16} /></button></div>}
        {screen === "home" && <Home categories={categories} selectedCategory={selectedCategory} selectedDifficulty={selectedDifficulty} onCategoryChange={setSelectedCategory} onDifficultyChange={setSelectedDifficulty} onStart={(category) => void startQuiz(category)} loading={loading} />}
        {screen === "quiz" && currentQuestion && (
          <Quiz
            key={currentIndex}
            question={currentQuestion}
            currentIndex={currentIndex}
            total={questions.length}
            selectedAnswer={selectedAnswer}
            onChoose={chooseAnswer}
            onNext={nextQuestion}
            onBack={() => setScreen("home")}
            loading={loading}
          />
        )}
        {screen === "results" && result && <Results result={result} score={score} savingIdentity={savingIdentity} onSaveIdentity={saveQuizIdentity} onRetry={() => void startQuiz(selectedCategory)} onHome={() => setScreen("home")} />}
        {screen === "history" && <History results={history} loading={loading} />}
        {screen === "add-question" && <AddQuestion categories={categories} saving={savingQuestion} onSubmit={addQuestion} />}
        {screen === "admin" && <Admin onQuestionsChanged={async () => setCategories(await request<string[]>("/categories"))} />}
      </main>
    </div>
  );
}

function AddQuestion({ categories, saving, onSubmit }: { categories: string[]; saving: boolean; onSubmit: (question: Omit<Question, "id"> & IdentityPayload) => Promise<boolean> }) {
  const [category, setCategory] = useState("");
  const [difficulty, setDifficulty] = useState<Difficulty>("Easy");
  const [text, setText] = useState("");
  const [options, setOptions] = useState(["", "", "", ""]);
  const [correctIndex, setCorrectIndex] = useState<number>();
  const [saved, setSaved] = useState(false);
  const [identity, setIdentity] = useState<IdentityDraft>({ mode: "name", firstName: "", lastName: "", initials: "" });

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaved(false);
    if (correctIndex === undefined) return;
    const wasSaved = await onSubmit({
      category: category.trim(),
      difficulty,
      text: text.trim(),
      options: options.map((option) => option.trim()),
      correct_answer: options[correctIndex].trim(),
      ...identityPayload(identity),
    });
    if (wasSaved) {
      setText("");
      setOptions(["", "", "", ""]);
      setCorrectIndex(undefined);
      setSaved(true);
    }
  }

  function updateOption(index: number, value: string) {
    setOptions((previous) => previous.map((option, optionIndex) => optionIndex === index ? value : option));
  }

  return (
    <section className="add-question-page">
      <div className="page-heading">
        <p className="eyebrow"><Plus size={15} /> Build your quiz library</p>
        <h1>Add a question</h1>
        <p>Write a question, add four choices, and select the correct answer. An administrator will review it before it appears in quizzes.</p>
      </div>
      <form className="question-form" onSubmit={(event) => void handleSubmit(event)}>
        {saved && <div className="success-banner" role="status"><Check size={18} /> Question submitted for approval. You can add another one below.</div>}
        <label className="form-field">
          <span>Topic</span>
          <input
            list="question-categories"
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            placeholder="Choose a topic or type a new one"
            maxLength={80}
            required
          />
          <datalist id="question-categories">{categories.map((item) => <option key={item} value={item} />)}</datalist>
          <small>Choose an existing topic or enter a new topic name.</small>
        </label>
        <label className="form-field"><span>Difficulty</span>
          <select value={difficulty} onChange={(event) => setDifficulty(event.target.value as Difficulty)}>
            {DIFFICULTIES.map((level) => <option key={level}>{level}</option>)}
          </select>
        </label>
        <label className="form-field">
          <span>Your question</span>
          <textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="Type your question here..." maxLength={500} rows={3} required />
        </label>
        <fieldset className="choice-fieldset">
          <legend>Answer choices <span>Select the circle beside the right answer.</span></legend>
          <div className="choice-list">
            {options.map((option, index) => (
              <label className={`choice-input ${correctIndex === index ? "choice-correct" : ""}`} key={index}>
                <input type="radio" name="correct-answer" checked={correctIndex === index} onChange={() => setCorrectIndex(index)} required={correctIndex === undefined} aria-label={`Mark choice ${index + 1} as correct`} />
                <span className="choice-letter">{String.fromCharCode(65 + index)}</span>
                <input type="text" value={option} onChange={(event) => updateOption(index, event.target.value)} placeholder={`Answer choice ${index + 1}`} maxLength={200} required />
                {correctIndex === index && <span className="correct-label">Correct</span>}
              </label>
            ))}
          </div>
        </fieldset>
        <IdentityFields
          identity={identity}
          onChange={setIdentity}
          idPrefix="question-author"
          required
        />
        <button className="primary-button submit-question" type="submit" disabled={saving}>
          {saving ? "Adding question..." : "Add question"} {!saving && <ArrowRight size={18} />}
        </button>
      </form>
    </section>
  );
}

function IdentityFields({ identity, onChange, idPrefix, required }: { identity: IdentityDraft; onChange: (value: IdentityDraft) => void; idPrefix: string; required: boolean }) {
  function update(patch: Partial<IdentityDraft>) {
    onChange({ ...identity, ...patch });
  }

  return (
    <fieldset className="identity-fieldset">
      <legend>Your details <span>{required ? "Required to add a question." : "Optional — add your name to this result."}</span></legend>
      <div className="identity-modes">
        <label><input type="radio" name={`${idPrefix}-mode`} checked={identity.mode === "name"} onChange={() => update({ mode: "name" })} /> First and last name</label>
        <label><input type="radio" name={`${idPrefix}-mode`} checked={identity.mode === "initials"} onChange={() => update({ mode: "initials" })} /> Initials</label>
      </div>
      {identity.mode === "name" ? (
        <div className="identity-inputs">
          <label className="identity-input"><span>First name</span><input autoComplete="given-name" id={`${idPrefix}-first`} maxLength={80} value={identity.firstName} onChange={(event) => update({ firstName: event.target.value })} required={required} /></label>
          <label className="identity-input"><span>Last name</span><input autoComplete="family-name" id={`${idPrefix}-last`} maxLength={80} value={identity.lastName} onChange={(event) => update({ lastName: event.target.value })} required={required} /></label>
        </div>
      ) : (
        <label className="identity-input"><span>Initials</span><input id={`${idPrefix}-initials`} maxLength={20} value={identity.initials} onChange={(event) => update({ initials: event.target.value })} required={required} /></label>
      )}
    </fieldset>
  );
}

function Home({ categories, selectedCategory, selectedDifficulty, onCategoryChange, onDifficultyChange, onStart, loading }: { categories: string[]; selectedCategory: string; selectedDifficulty: Difficulty; onCategoryChange: (value: string) => void; onDifficultyChange: (value: Difficulty) => void; onStart: (category?: string) => void; loading: boolean }) {
  return (
    <section className="home-page">
      <div className="hero">
        <div className="eyebrow"><Sparkles size={16} /> Learn something new today</div>
        <h1>Curiosity is your<br /><span>superpower.</span></h1>
        <p>Challenge yourself with quick, thoughtful quizzes on the topics you love. No pressure, just progress.</p>
        <div className="start-panel">
          <div className="start-controls">
            <label className="start-field"><span>Choose a topic</span>
              <select id="category" value={selectedCategory} onChange={(event) => onCategoryChange(event.target.value)}>
                <option>All topics</option>
                {categories.map((category) => <option key={category}>{category}</option>)}
              </select>
            </label>
            <label className="start-field"><span>Difficulty</span>
              <select value={selectedDifficulty} onChange={(event) => onDifficultyChange(event.target.value as Difficulty)}>
                {DIFFICULTIES.map((level) => <option key={level}>{level}</option>)}
              </select>
            </label>
            <button className="primary-button" onClick={() => onStart()} disabled={loading}>
              {loading ? "Loading..." : "Start quiz"} <ArrowRight size={18} />
            </button>
          </div>
          <div className="panel-note"><Clock3 size={15} /> {QUESTION_TIME_MS / 1000} seconds per question <span>•</span> Up to 15 questions <span>•</span> <BarChart3 size={15} /> Instant results</div>
        </div>
      </div>
      <div className="topic-section">
        <div className="section-heading"><div><p className="eyebrow">Explore your interests</p><h2>Pick a subject, get curious.</h2></div><span className="topic-count">{categories.length} topics</span></div>
        <div className="topic-grid">
          {categories.map((category, index) => <button key={category} className={`topic-card topic-${index % 4}`} onClick={() => onStart(category)} disabled={loading}><span className="topic-icon">{["✦", "◈", "⌘", "◎"][index % 4]}</span><strong>{category}</strong><span>Test your knowledge <ArrowRight size={15} /></span></button>)}
        </div>
      </div>
    </section>
  );
}

function Quiz({ question, currentIndex, total, selectedAnswer, onChoose, onNext, onBack, loading }: { question: Question; currentIndex: number; total: number; selectedAnswer?: string; onChoose: (answer: string) => void; onNext: () => void; onBack: () => void; loading: boolean }) {
  const [startedAt] = useState(() => ({ wall: Date.now(), monotonic: performance.now() }));
  const [secondsLeft, setSecondsLeft] = useState(QUESTION_TIME_MS / 1000);
  const [timedOut, setTimedOut] = useState(false);
  const finished = useRef(false);
  const answered = Boolean(selectedAnswer) || timedOut;

  useEffect(() => {
    if (answered) return;
    const timer = window.setInterval(() => {
      if (finished.current) return;
      const remaining = remainingQuestionTime(startedAt);
      setSecondsLeft(Math.ceil(remaining / 1000));
      if (remaining === 0) {
        finished.current = true;
        setTimedOut(true);
      }
    }, 100);
    return () => window.clearInterval(timer);
  }, [answered, startedAt]);

  function selectAnswer(option: string) {
    if (finished.current) return;
    const remaining = remainingQuestionTime(startedAt);
    setSecondsLeft(Math.ceil(remaining / 1000));
    finished.current = true;
    if (remaining === 0) {
      setTimedOut(true);
      return;
    }
    onChoose(option);
  }

  return (
    <section className="quiz-page">
      <div className="quiz-top"><button className="back-button" onClick={onBack}><ChevronLeft size={17} /> Exit quiz</button><span>Question {currentIndex + 1} of {total}</span></div>
      <div className="progress-track"><div style={{ width: `${((currentIndex + 1) / total) * 100}%` }} /></div>
      <div className="quiz-card">
        <div className="question-meta">
          <div className="quiz-category">{question.category} · {question.difficulty}</div>
          <div className={`question-timer ${secondsLeft <= 3 ? "timer-warning" : ""}`} role="timer" aria-label="Time remaining">
            <Clock3 size={16} aria-hidden="true" /> {secondsLeft}s
          </div>
        </div>
        <h1>{question.text}</h1>
        <p className="quiz-instruction">Select the best answer</p>
        <div className="answers">
          {question.options.map((option, index) => {
            const isSelected = selectedAnswer === option;
            const isCorrect = answered && option === question.correct_answer;
            return <button key={option} className={`answer-option ${isSelected ? "selected" : ""} ${isCorrect ? "correct" : ""} ${isSelected && !isCorrect ? "incorrect" : ""}`} onClick={() => selectAnswer(option)} disabled={answered}><span className="option-letter">{String.fromCharCode(65 + index)}</span><span>{option}</span>{isCorrect && <Check size={19} />}{isSelected && !isCorrect && <X size={19} />}</button>;
          })}
        </div>
        {answered && <div className={`feedback ${selectedAnswer === question.correct_answer ? "feedback-correct" : "feedback-incorrect"}`} role="status">{timedOut ? `Time's up! The answer is ${question.correct_answer}.` : selectedAnswer === question.correct_answer ? "Nice work! That’s correct." : `Not quite — the answer is ${question.correct_answer}.`}</div>}
        <button className="primary-button next-button" onClick={onNext} disabled={!answered || loading}>{currentIndex === total - 1 ? "See my results" : "Next question"} <ArrowRight size={18} /></button>
      </div>
    </section>
  );
}

function Results({ result, score, savingIdentity, onSaveIdentity, onRetry, onHome }: { result: Result; score: number; savingIdentity: boolean; onSaveIdentity: (quizId: number, identity: IdentityPayload) => Promise<boolean>; onRetry: () => void; onHome: () => void }) {
  const percentage = Math.round((score / result.total) * 100);
  const [identity, setIdentity] = useState<IdentityDraft>({ mode: "name", firstName: "", lastName: "", initials: "" });
  const [identitySkipped, setIdentitySkipped] = useState(false);

  async function handleSaveIdentity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const saved = await onSaveIdentity(result.id, identityPayload(identity));
    if (saved) setIdentitySkipped(true);
  }

  return (
    <section className="results-page">
      <div className="results-card">
        <div className="trophy"><Trophy size={30} /></div>
        <p className="eyebrow">Quiz complete</p>
        <h1>{percentage >= 70 ? "You’re on a roll!" : "Keep exploring!"}</h1>
        <p className="result-subtitle">You finished the {result.category}{result.difficulty ? ` · ${result.difficulty}` : ""} quiz.</p>
        <div className="score-circle"><strong>{score}</strong><span>out of {result.total}</span></div>
        <p className="score-message">{percentage >= 70 ? "A strong showing. Your curiosity is paying off." : "Every question is a step forward. Try again and beat your score."}</p>
        {result.participant_name ? (
          <p className="identity-thanks" role="status">Result saved for {result.participant_name}.</p>
        ) : identitySkipped ? (
          <p className="identity-thanks">You can add your name the next time you take a quiz.</p>
        ) : (
          <form className="result-identity-form" onSubmit={(event) => void handleSaveIdentity(event)}>
            <IdentityFields identity={identity} onChange={setIdentity} idPrefix="quiz-participant" required />
            <div className="identity-actions">
              <button className="secondary-button" type="button" onClick={() => setIdentitySkipped(true)}>Skip for now</button>
              <button className="primary-button" type="submit" disabled={savingIdentity}>{savingIdentity ? "Saving..." : "Save my name"}</button>
            </div>
          </form>
        )}
        <div className="result-actions"><button className="secondary-button" onClick={onHome}>Back to explore</button><button className="primary-button" onClick={onRetry}>Try again <RotateCcw size={17} /></button></div>
      </div>
    </section>
  );
}

function History({ results, loading }: { results: Result[]; loading: boolean }) {
  return <section className="history-page"><div className="page-heading"><p className="eyebrow">Your journey</p><h1>My progress</h1><p>Keep going — consistency is the key to getting better.</p></div>{loading ? <div className="loading-state">Loading your history...</div> : results.length === 0 ? <div className="empty-state"><BarChart3 size={30} /><h2>No quizzes yet</h2><p>Take your first quiz to start tracking your progress.</p></div> : <div className="history-list">{results.map((item) => <div className="history-item" key={item.id}><div className="history-icon"><Trophy size={18} /></div><div><strong>{item.category}{item.difficulty ? ` · ${item.difficulty}` : ""}</strong><span>{new Date(item.completed_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}{item.participant_name ? ` · ${item.participant_name}` : ""}</span></div><div className="history-score"><strong>{item.score}/{item.total}</strong><span>{Math.round((item.score / item.total) * 100)}%</span></div></div>)}</div>}</section>;
}

function identityPayload(identity: IdentityDraft): IdentityPayload {
  if (identity.mode === "initials") return { initials: identity.initials.trim() };
  return { first_name: identity.firstName.trim(), last_name: identity.lastName.trim() };
}

export default App;

