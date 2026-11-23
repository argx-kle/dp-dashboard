/* react-bits CountUp (TS-TW). Adapted: optional `format`, honours prefers-reduced-motion, and re-renders
   never reset the displayed value (the formatter is read through a ref). */

import { useMotionValue, useReducedMotion, useSpring } from 'motion/react';
import { useCallback, useEffect, useRef } from 'react';

interface CountUpProps {
  to: number;
  from?: number;
  delay?: number;
  duration?: number;
  className?: string;
  startWhen?: boolean;
  decimals?: number;
  format?: (value: number) => string;
}

export default function CountUp({ to, from = 0, delay = 0, duration = 0.9, className = '', startWhen = true, decimals, format }: CountUpProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const reduced = useReducedMotion();
  const motionValue = useMotionValue(from);

  // Critically damped (damping = 2·√stiffness, mass 1) so the number settles within about `duration`.
  // The old damping (26 + 40/duration) was heavily overdamped and took ~2.5 s.
  const stiffness = 160 * (1 / duration);
  const damping = 2 * Math.sqrt(stiffness);
  const springValue = useSpring(motionValue, { damping, stiffness, restDelta: 0.01, restSpeed: 0.01 });
  // Starts on mount, not when scrolled into view: a figure below the fold must never sit at its start value
  // (a screenshot or print showed "0 of 38" for 32 of 38, 2026-11-22).

  const maxDecimals = decimals ?? Math.max(getDecimalPlaces(from), getDecimalPlaces(to));

  const formatValue = useCallback(
    (latest: number) => {
      if (format) return format(latest);
      return Intl.NumberFormat('en-GB', { useGrouping: true, minimumFractionDigits: maxDecimals, maximumFractionDigits: maxDecimals }).format(latest);
    },
    [maxDecimals, format],
  );
  const formatRef = useRef(formatValue);
  formatRef.current = formatValue;

  // Reflect the current spring value on every render (never the start value, so re-renders don't reset the text).
  useEffect(() => {
    if (ref.current) ref.current.textContent = formatRef.current(reduced ? to : springValue.get());
  });

  useEffect(() => {
    if (reduced) {
      motionValue.jump(to);
      springValue.jump(to);
      if (ref.current) ref.current.textContent = formatRef.current(to);
      return;
    }
    if (startWhen) {
      const id = setTimeout(() => motionValue.set(to), delay * 1000);
      // Printing (or a PDF) mid-animation shows the final value, never a partial one.
      const settle = () => {
        motionValue.jump(to);
        springValue.jump(to);
        if (ref.current) ref.current.textContent = formatRef.current(to);
      };
      const print = window.matchMedia?.('print');
      const onPrint = (e: MediaQueryListEvent) => e.matches && settle();
      window.addEventListener('beforeprint', settle);
      print?.addEventListener?.('change', onPrint);
      return () => {
        clearTimeout(id);
        window.removeEventListener('beforeprint', settle);
        print?.removeEventListener?.('change', onPrint);
      };
    }
  }, [startWhen, motionValue, springValue, to, delay, reduced]);

  useEffect(() => {
    const unsubscribe = springValue.on('change', (latest: number) => {
      if (ref.current) ref.current.textContent = formatRef.current(latest);
    });
    return () => unsubscribe();
  }, [springValue]);

  return <span className={className} ref={ref} aria-hidden="true" />;
}

function getDecimalPlaces(num: number): number {
  const str = num.toString();
  if (str.includes('.')) {
    const decimals = str.split('.')[1];
    if (parseInt(decimals) !== 0) return decimals.length;
  }
  return 0;
}
