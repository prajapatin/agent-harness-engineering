import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function generateThreadId(): string {
  return `dashboard_${Math.floor(Date.now() / 1000)}`;
}
