"use client";

import { Moon, Sun } from "lucide-react";
import type { MouseEvent } from "react";

import { Button } from "@/components/ui/button";

/** Switches between light and dark, and remembers the choice in the browser. */
export function ThemeToggle() {
  function toggle({ currentTarget }: MouseEvent) {
    const root = document.documentElement;
    const apply = () => {
      const theme = root.classList.toggle("dark") ? "dark" : "light";
      try {
        localStorage.setItem("theme", theme);
      } catch {
        // Storage is blocked: the choice lasts until the page is closed.
      }
    };
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still || !document.startViewTransition) return apply();
    const { left, top, width, height } = currentTarget.getBoundingClientRect();
    root.style.setProperty("--iris", `${left + width / 2}px ${top + height / 2}px`);
    document.startViewTransition(apply);
  }

  return (
    <Button variant="ghost" size="icon" aria-label="Switch between light and dark" onClick={toggle}>
      <Sun className="hidden dark:block" />
      <Moon className="dark:hidden" />
    </Button>
  );
}
