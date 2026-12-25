// hooks/useKeyboardShortcuts.tsx
import { useEffect } from "react";
import { useTrafficStore } from "../store/TrafficStore";

export default function useKeyboardShortcuts(
  onStart: () => void,
  onStop: () => void
) {
  const { isRunning } = useTrafficStore();

  useEffect(() => {
    const handleKeyPress = (e: KeyboardEvent) => {
      // Skip shortcuts while focus is inside text inputs
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) {
        return;
      }

      // Space — toggle simulation start / stop
      if (e.code === "Space") {
        e.preventDefault();
        if (isRunning) {
          onStop();
        } else {
          onStart();
        }
      }
    };

    window.addEventListener("keydown", handleKeyPress);
    return () => window.removeEventListener("keydown", handleKeyPress);
  }, [isRunning, onStart, onStop]);
}