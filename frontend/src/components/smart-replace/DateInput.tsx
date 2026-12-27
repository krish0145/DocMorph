import { useRef } from 'react';
import { Calendar as CalendarIcon } from 'lucide-react';

const DMY_RE = /^(\d{2})\/(\d{2})\/(\d{4})$/;
const ISO_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

export function isLeapYear(year: number): boolean {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

export function daysInMonth(month: number, year: number): number {
  if (month === 2) return isLeapYear(year) ? 29 : 28;
  if ([4, 6, 9, 11].includes(month)) return 30;
  return 31;
}

/** Validate a DD/MM/YYYY string against real calendar rules (incl. leap years). */
export function validateDmyDate(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const match = DMY_RE.exec(trimmed);
  if (!match) {
    return 'Enter date as DD/MM/YYYY (e.g., 25/12/2026).';
  }
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  if (year < 1000 || year > 9999) {
    return 'Year must be between 1000 and 9999.';
  }
  if (month < 1 || month > 12) {
    return `${trimmed} is not a valid date (month must be 01–12).`;
  }
  const maxDay = daysInMonth(month, year);
  if (day < 1 || day > maxDay) {
    return `${trimmed} is not a valid calendar date.`;
  }
  return null;
}

export function isValidDmyDate(value: string): boolean {
  return DMY_RE.test(value.trim()) && validateDmyDate(value) === null;
}

export function dmyToIso(value: string): string | null {
  if (!isValidDmyDate(value)) return null;
  const [, d, m, y] = DMY_RE.exec(value.trim())!;
  return `${y}-${m}-${d}`;
}

export function isoToDmy(value: string): string {
  const match = ISO_RE.exec(value.trim());
  if (!match) return value;
  const [, y, m, d] = match;
  return `${d}/${m}/${y}`;
}

function formatDmyInput(raw: string, allowTextual: boolean): string {
  // Preserve detected textual dates (e.g. "25 December 2026") on the Existing Date field
  if (allowTextual && /[a-zA-Z]/.test(raw)) {
    return raw;
  }
  // Convert pasted ISO YYYY-MM-DD into DD/MM/YYYY automatically
  const isoMatch = ISO_RE.exec(raw.trim());
  if (isoMatch) {
    return `${isoMatch[3]}/${isoMatch[2]}/${isoMatch[1]}`;
  }
  // Allow slash/dash/dot typed naturally and strip everything except digits
  const digits = raw.replace(/\D/g, '').slice(0, 8);
  if (digits.length <= 2) return digits;
  if (digits.length <= 4) return `${digits.slice(0, 2)}/${digits.slice(2)}`;
  return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`;
}

interface DateInputProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel: string;
  /** When true, allows non-numeric textual dates (e.g. "25 December 2026") from auto-detection. */
  allowTextual?: boolean;
  /** Show inline calendar validation error when a DD/MM/YYYY value is incomplete or invalid. */
  validationError?: string | null;
}

export function DateInput({
  value,
  onChange,
  placeholder = 'DD/MM/YYYY',
  ariaLabel,
  allowTextual = false,
  validationError,
}: DateInputProps) {
  const pickerRef = useRef<HTMLInputElement>(null);
  const isoValue = dmyToIso(value) ?? '';

  const openPicker = () => {
    const el = pickerRef.current;
    if (!el) return;
    if (typeof el.showPicker === 'function') {
      try {
        el.showPicker();
        return;
      } catch {
        // Fallback below if browser blocks programmatic showPicker
      }
    }
    el.click();
  };

  return (
    <div className="space-y-1">
      <div className="relative flex items-center">
        <input
          type="text"
          inputMode={allowTextual ? 'text' : 'numeric'}
          value={value}
          onChange={(e) => onChange(formatDmyInput(e.target.value, allowTextual))}
          placeholder={placeholder}
          aria-label={ariaLabel}
          aria-invalid={Boolean(validationError)}
          className={`w-full cursor-text rounded-lg border bg-dm-bg py-2 pl-3 pr-10 text-sm text-dm-primary caret-dm-accent placeholder:text-dm-muted/60 focus:outline-none focus:ring-2 ${
            validationError
              ? 'border-dm-error focus:ring-dm-error/40'
              : 'border-dm-border focus:border-dm-accent focus:ring-dm-accent/30'
          }`}
        />
        <button
          type="button"
          onClick={openPicker}
          title="Choose date from calendar"
          aria-label={`Open calendar picker for ${ariaLabel}`}
          className="absolute right-1.5 inline-flex h-7 w-7 items-center justify-center rounded-md text-dm-muted transition hover:bg-dm-secondary hover:text-dm-accent"
        >
          <CalendarIcon className="h-4 w-4" aria-hidden="true" />
        </button>
        <input
          ref={pickerRef}
          type="date"
          tabIndex={-1}
          aria-hidden="true"
          value={isoValue}
          onChange={(e) => {
            if (e.target.value) onChange(isoToDmy(e.target.value));
          }}
          className="pointer-events-none absolute right-2 top-full h-0 w-0 opacity-0"
        />
      </div>
      {validationError && (
        <p role="alert" className="text-[11px] text-dm-error">
          {validationError}
        </p>
      )}
    </div>
  );
}
