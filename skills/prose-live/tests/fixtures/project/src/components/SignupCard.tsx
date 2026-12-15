import { useState } from "react";
import type { ReactNode } from "react";

type Props = { name: string; children?: ReactNode };

const LIMITS: Array<number> = [3];

export function SignupCard({ name }: Props) {
  const [open, setOpen] = useState<boolean>(false);
  return (
    <section className="signup" aria-label="Sign up">
      <h2>Create your account</h2>
      <p>
        Welcome back, {name}! Your notes stay <strong>private</strong> by default.
      </p>
      <input type="email" placeholder="you@example.com" />
      <input type="text" placeholder="Your display name" />
      <img src="/hero.png" alt="A notebook open on a desk" />
      {open && <p className="hint">We will never share your address.</p>}
      <button onClick={() => setOpen(!open)} title={"Show details"}>
        {/* shown to every visitor */}
        Start writing
      </button>
      <p>Our editor is built in order to keep you writing.</p>
      <a href="https://example.com/terms">Read the terms</a>
    </section>
  );
}
