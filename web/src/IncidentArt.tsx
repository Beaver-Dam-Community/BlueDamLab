// All scenes share the same river and shoreline. The foreground depicts the task.
export function IncidentArt({ access, audit, backup }: { access: boolean; audit?: boolean; backup?: boolean }) {
  const pattern = backup ? 'backup-grid' : audit ? 'audit-grid' : access ? 'access-grid' : 'recovery-grid'
  return (
    <svg className="incident-art" viewBox="0 0 520 162" aria-hidden="true" fill="none">
      <defs>
        <pattern id={pattern} width="16" height="16" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r="1" fill="currentColor" opacity=".2" />
        </pattern>
      </defs>
      <path fill={'url(#' + pattern + ')'} d="M0 0h520v162H0z" />
      <circle cx={access || backup ? 392 : 118} cy="63" r="27" fill="#fffae4" />
      <g transform={access || backup ? undefined : 'translate(520 0) scale(-1 1)'}>
        <path
          fill="currentColor"
          opacity=".12"
          d="M0 100l74-42 52 26 41-11 91 43 84-23 57-31 39 19 40-30 42 26v85H0z"
        />
        <path
          fill="currentColor"
          opacity=".26"
          d="M0 90l61 20 44-17 71 24 122 20 68-23 48-13 39-15 67 30v46H0z"
        />
        <path fill="currentColor" opacity=".21" d="M0 129h520v33H0z" />
        <path
          stroke="white"
          opacity=".85"
          strokeWidth="2"
          d="M0 131h520M96 145h61m-17-6h47m173 8h101m-135-8h79M59 155h49m135-1h56"
        />
        {[
          [-2, 80],
          [19, 64],
          [37, 48],
          [65, 32],
          [440, 38],
          [459, 56],
          [488, 76],
          [514, 51],
        ].map(([x, h]) => (
          <path
            key={x}
            transform={'translate(' + x + ' 134) scale(' + h / 60 + ')'}
            d="M-2 0v-8h-16l9-16h-5l9-16h-5L0-60l10 20H5l9 16H9l9 16H2v8z"
            fill="currentColor"
            opacity=".7"
          />
        ))}
        <path d="M62 42h53m-35-6h21m322 2h38m-26-6h13" stroke="white" strokeWidth="3" strokeLinecap="round" />
      </g>
      <g stroke="#153e43" strokeWidth="2.6" strokeLinejoin="round" strokeLinecap="round">
        {backup ? (
          <>
            <path d="M132 82h247" strokeDasharray="4 7" />
            <path d="M184 45v74c0 24 114 24 114 0V45" fill="#fffdf7" />
            <path d="M184 69c0 24 114 24 114 0v25c0 24-114 24-114 0z" fill="#b8a8ef" />
            <ellipse cx="241" cy="45" rx="57" ry="19" fill="#d7ccfa" />
            <ellipse cx="241" cy="45" rx="31" ry="8" fill="#fffdf7" />
            <path d="M198 72l7 2m-7 25 7 2m-7 23 7 2" strokeWidth="4" />
            <g transform="translate(318 65) rotate(-42)">
              <path fill="#ffcc6c" d="M-26 -9h-73l-11 10 9 9h14v-8h9v8h12v-8h9v8h31a29 29 0 1 0 0-19z" />
              <circle cx="10" r="10" fill="#fffdf7" />
              <path d="M-94 -3h62" stroke="#fff7df" strokeWidth="3" />
            </g>
          </>
        ) : audit ? (
          <>
            <path d="M123 81h277" strokeDasharray="4 7" />
            <rect x="186" y="24" width="128" height="113" rx="12" fill="#fffdf7" />
            <path d="M186 51h128" />
            <path stroke="#ab6a30" strokeWidth="5" d="M199 38h1m9 0h1m9 0h1" />
            {[68, 90, 112].map((y) => (
              <g key={y} transform={'translate(201 ' + y + ')'}>
                <circle r="4.5" fill={y === 90 ? '#ffd79c' : '#87d7bb'} />
                <path d="M15 0h48m9 0h14" />
              </g>
            ))}
            <path d="M330 111l24 23" strokeWidth="12" />
            <path d="M330 111l24 23" stroke="#f6ad50" strokeWidth="6" />
            <circle cx="306" cy="88" r="33" fill="#f5b557" />
            <circle cx="306" cy="88" r="25" fill="#fff9e8" />
            <path d="M287 88h8l5 -10 8 21 6 -11h11" strokeWidth="3.5" />
          </>
        ) : access ? (
          <>
            <path d="M167 85h186" strokeDasharray="4 7" />
            {[151, 369].map((x) => (
              <g key={x} transform={'translate(' + x + ' 83)'}>
                <circle r="23" fill="#f7fffc" />
                <circle cy="-5" r="6" fill="#8ddac9" />
                <path d="M-11 11c1-12 21-12 22 0" fill="#8ddac9" />
              </g>
            ))}
            <path d="M260 19q18 13 49 18v42q-1 39-49 63-48-24-49-63V37q31-5 49-18Z" fill="#164c4c" />
            <path d="M260 28q18 12 40 15v35q0 32-40 55-40-23-40-55V43q22-3 40-15Z" fill="#94e1ca" />
            <path d="M260 29q18 12 39 15v34q0 31-39 54" fill="#5bc6aa" stroke="none" />
            <circle cx="260" cy="75" r="28" fill="#fffcf0" />
            <path d="M255 76a8 8 0 1 1 10 0l3 13h-16z" fill="#164c4c" />
          </>
        ) : (
          <>
            <path d="M199 62h80v74h-80z" fill="#569bcc" />
            <path d="M212 48h80v80h-80z" fill="#90cdf3" />
            <path d="M225 32h57l22 23v65h-79z" fill="#fffef5" />
            <path d="M282 32v23h22" fill="#b3ddfa" />
            <path d="M240 53h24m-24 14h47m-47 12h25m-25 12h18" />
            <circle cx="303" cy="106" r="33" fill="#17485a" />
            <path d="M283 105a20 20 0 1 1 5 15m-5-25v11h11m9-12v12l9 5" stroke="#eefaff" strokeWidth="3.5" />
            <path d="M177 89h-39m31-7 8 7-8 7m176-21h35m-27-7-8 7 8 7" />
          </>
        )}
      </g>
    </svg>
  )
}
