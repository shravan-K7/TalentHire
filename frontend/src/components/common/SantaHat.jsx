function SantaHat({ className = '', size = 20 }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 32 28"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M5 18C6.5 9.5 13 4 21.5 5.5C24.5 6 26.5 8 27 11C23 9.5 19.5 10.5 17.5 13.5C15.5 15 13 17.5 11.5 18H5Z"
        fill="#E53935"
      />
      <rect x="3.5" y="16.5" width="16" height="4.2" rx="2.1" fill="#FFFFFF" />
      <circle cx="27.2" cy="11.2" r="2.8" fill="#FFFFFF" />
    </svg>
  );
}

export default SantaHat;
