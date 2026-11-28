interface BrandMarkProps {
  className?: string;
}

/**
 * Original AfterClass brand mark: two overlapping organic conversation/connection
 * arcs representing the transition from campus attendance to genuine connection.
 */
export function BrandMark({ className = "h-9 w-9" }: BrandMarkProps) {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="18" fill="#201C2B" />
      <path
        d="M16 34C16 23.5066 24.5066 15 35 15H39C45.0751 15 50 19.9249 50 26C50 32.0751 45.0751 37 39 37H27L19 44V34.8C17.12 34.48 16 34.25 16 34Z"
        fill="#F45B87"
        fillOpacity="0.92"
      />
      <path
        d="M48 31C48 40.3888 40.3888 48 31 48H27C21.4772 48 17 43.5228 17 38C17 32.4772 21.4772 28 27 28H38L45 22V30.2C46.88 30.5 48 30.75 48 31Z"
        fill="#B5A0F5"
        fillOpacity="0.86"
      />
      <circle cx="32" cy="32.5" r="4.2" fill="#FAF6F2" />
    </svg>
  );
}
