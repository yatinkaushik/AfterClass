import { lazy, Suspense, useRef, useState } from "react";
import { ArrowDown, ArrowRight, CalendarDays, HeartHandshake, LockKeyhole, Moon, ShieldCheck, Sparkles, Sun } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import type { AuthMode } from "@/components/LandingAuthDialog";
import { useAuthStore } from "@/stores/authStore";
import "@/styles/landing.css";

const LandingAuthDialog = lazy(() => import("@/components/LandingAuthDialog")
  .then(({ LandingAuthDialog }) => ({ default: LandingAuthDialog })));

const features = [
  { icon: Sparkles, title: "Secret Crush", description: "Save up to five campus handles in private. A crush is revealed only when you both add each other." },
  { icon: HeartHandshake, title: "Mutual matches", description: "See what you have in common. If you both like each other, you can start a chat." },
  { icon: CalendarDays, title: "Campus Hangouts", description: "Find people for coffee at Java Green, badminton at Tech Park, or your next study session." },
  { icon: LockKeyhole, title: "Privacy on your terms", description: "Use Incognito to limit who can discover you. Block or report someone directly in the app." },
];

export function LandingAuthPage() {
  const theme = useAuthStore((state) => state.theme);
  const toggleTheme = useAuthStore((state) => state.toggleTheme);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<AuthMode>("login");
  const [authRequested, setAuthRequested] = useState(false);
  const ThemeIcon = theme === "dark" ? Sun : Moon;

  function openAuth(nextMode: AuthMode) {
    setMode(nextMode);
    if (dialogRef.current) dialogRef.current.showModal();
    else setAuthRequested(true);
  }

  return (
    <div className="landing">
      <a className="landing-skip" href="#landing-main">Skip to content</a>
      <header className="landing-header landing-container">
        <a href="/" className="landing-wordmark" aria-label="AfterClass home">
          <BrandMark className="size-9" />
          <span>AfterClass</span>
        </a>
        <div className="flex items-center gap-2 sm:gap-4">
          <button type="button" className="landing-theme" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>
            <ThemeIcon size={18} aria-hidden="true" />
          </button>
          <button type="button" className="landing-button landing-secondary" onClick={() => openAuth("login")}>Sign in</button>
        </div>
      </header>

      <main id="landing-main" tabIndex={-1}>
        <section className="landing-hero landing-container" aria-labelledby="landing-title">
          <div className="landing-hero-copy">
            <p className="landing-eyebrow">Campus dating &amp; discovery</p>
            <h1 id="landing-title">Something more<br className="hidden sm:inline" /> than <em>attendance.</em></h1>
            <p className="landing-intro">Your next favourite person might already be on campus. Meet fellow SRM Kattankulathur students for dates, friendship, and plans after class.</p>
            <div className="landing-actions">
              <button type="button" className="landing-button ac-primary" onClick={() => openAuth("register")}>
                Create an account <ArrowRight size={18} aria-hidden="true" />
              </button>
              <a href="#campus" className="landing-text-link">How it works <ArrowDown size={15} aria-hidden="true" /></a>
            </div>
            <p className="landing-eligibility"><ShieldCheck size={16} aria-hidden="true" /> For current students aged 18 and above</p>
          </div>

          <figure className="landing-preview">
            <div className="landing-preview-stage" aria-hidden="true">
              <div className="landing-preview-back">
                <img src="/portraits/aarav.webp" alt="" width="620" height="620" />
              </div>
              <div className="landing-preview-front">
                <img src="/portraits/ananya.webp" alt="" width="620" height="620" fetchPriority="high" />
                <div className="landing-preview-caption">
                  <strong>Ananya, 23</strong>
                  <span>SRM Kattankulathur</span>
                </div>
              </div>
              <div className="landing-preview-note">
                <HeartHandshake size={22} aria-hidden="true" />
                <div><strong>Something in common</strong><span>Filter coffee &amp; late-night playlists</span></div>
              </div>
            </div>
            <figcaption>Product preview · Fictional student profiles</figcaption>
          </figure>
        </section>

        <section id="campus" className="landing-section landing-container" aria-labelledby="campus-title">
          <div className="landing-section-heading">
            <p className="landing-eyebrow">Made for campus life</p>
            <h2 id="campus-title">Meet people who<br className="hidden sm:inline" /> share your campus.</h2>
            <p>AfterClass starts at SRM Kattankulathur. Discovery connects you with eligible students at your own campus, with room for more universities as AfterClass grows.</p>
          </div>
          <div className="landing-features">
            {features.map(({ icon: Icon, title, description }) => (
              <article key={title}>
                <Icon size={25} aria-hidden="true" />
                <h3>{title}</h3>
                <p>{description}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="verification" className="landing-section landing-container landing-verification" aria-labelledby="verification-title">
          <div className="landing-section-heading">
            <p className="landing-eyebrow">Campus verification</p>
            <h2 id="verification-title">Your campus is your way in.</h2>
            <p>Choose your university, enter your institutional email, and confirm you’re a current student aged 18 or over. For SRM Kattankulathur, use your <strong>@srmist.edu.in</strong> address.</p>
          </div>
          <ol className="landing-steps">
            <li><strong>Use your campus email</strong><span>Registration checks that your email domain matches the campus you choose.</span></li>
            <li><strong>Enter your six-digit code</strong><span>This local version saves codes to a simulated email outbox. It does not send email to your inbox.</span></li>
            <li><strong>Discover your campus</strong><span>Once your code is accepted, you can enter AfterClass.</span></li>
          </ol>
        </section>

        <section className="landing-section landing-container landing-care" aria-labelledby="care-title">
          <div className="landing-section-heading">
            <p className="landing-eyebrow">Looking out for each other</p>
            <h2 id="care-title">Make room for good connections.</h2>
          </div>
          <div className="landing-features">
            <article id="privacy"><h3>Privacy</h3><p>Keep Secret Crush entries private until they’re mutual, and manage your visibility with Incognito in your profile.</p></article>
            <article id="safety"><h3>Safety</h3><p>Use the shield control on a profile or in a chat to block or report someone. For a first meetup, choose a public campus spot.</p></article>
            <article id="community"><h3>Community guidelines</h3><p>Respect consent and boundaries. Don’t harass others, impersonate someone, or share another person’s private information. Formal guidelines are in development.</p></article>
          </div>
        </section>
      </main>

      <footer className="landing-footer landing-container">
        <a href="/" className="landing-wordmark" aria-label="AfterClass home"><BrandMark className="size-8" /><span>AfterClass</span></a>
        <nav aria-label="Privacy and community">
          <a href="#privacy">Privacy</a><a href="#safety">Safety</a><a href="#community">Community guidelines</a>
        </nav>
      </footer>

      {authRequested && <Suspense fallback={<p className="landing-auth-loading" role="status">Opening account form…</p>}>
        <LandingAuthDialog dialogRef={dialogRef} mode={mode} setMode={setMode} />
      </Suspense>}
    </div>
  );
}
