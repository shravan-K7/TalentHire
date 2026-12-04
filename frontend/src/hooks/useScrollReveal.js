import { useEffect } from "react";

/**
 * Reveals marked public-page content once when it enters the viewport.
 * It intentionally uses IntersectionObserver rather than a scroll listener so
 * dynamically loaded cards remain inexpensive to animate.
 */
export default function useScrollReveal(rootRef) {
  useEffect(() => {
    const root = rootRef?.current;
    if (!root || typeof window === "undefined") return undefined;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const revealImmediately = () => {
      root.querySelectorAll("[data-reveal]").forEach((element) => {
        element.classList.add("is-revealed");
      });
    };

    if (reduceMotion.matches || !("IntersectionObserver" in window)) {
      revealImmediately();
      return undefined;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("is-revealed");
          observer.unobserve(entry.target);
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -48px" }
    );

    const observe = (element) => {
      if (element.dataset.revealObserved) return;
      element.dataset.revealObserved = "true";

      // Keep content visible above the fold, then animate only later sections.
      if (element.getBoundingClientRect().top < window.innerHeight * 0.9) {
        element.classList.add("is-revealed");
      } else {
        element.classList.add("reveal-ready");
        observer.observe(element);
      }
    };

    const observeReveals = () => root.querySelectorAll("[data-reveal]").forEach(observe);
    observeReveals();

    const mutations = new MutationObserver(observeReveals);
    mutations.observe(root, { childList: true, subtree: true });

    return () => {
      mutations.disconnect();
      observer.disconnect();
      // React Strict Mode replays effects in development. Clear this internal
      // marker so the replacement observer can register the same nodes.
      root.querySelectorAll("[data-reveal]").forEach((element) => {
        delete element.dataset.revealObserved;
      });
    };
  }, [rootRef]);
}
