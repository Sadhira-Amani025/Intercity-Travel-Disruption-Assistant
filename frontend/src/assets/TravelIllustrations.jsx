import React from 'react';

export function HeroNetworkIllustration() {
  return (
    <svg
      viewBox="0 0 480 280"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Intercity train, bus, and flight recovery route network"
      style={{ width: '100%', height: 'auto', display: 'block' }}
    >
      {/* Subtle coordinate lines */}
      <path d="M24 70H456" stroke="#1E3A5F" strokeWidth="1" strokeDasharray="4 6" />
      <path d="M24 140H456" stroke="#1E3A5F" strokeWidth="1" strokeDasharray="4 6" />
      <path d="M24 210H456" stroke="#1E3A5F" strokeWidth="1" strokeDasharray="4 6" />

      {/* Interrupted primary path */}
      <path
        d="M54 205C130 205 155 145 235 145"
        stroke="#64748B"
        strokeWidth="3"
        strokeDasharray="6 6"
      />
      {/* Disruption marker */}
      <circle cx="235" cy="145" r="14" fill="#3B1D2A" stroke="#F97316" strokeWidth="2.5" />
      <path d="M235 138V146" stroke="#FDBA74" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="235" cy="151" r="1.5" fill="#FDBA74" />

      {/* Recovered alternate routes */}
      <path
        d="M54 205C120 120 185 72 285 72C345 72 385 95 426 112"
        stroke="#3B82F6"
        strokeWidth="3.5"
        strokeLinecap="round"
      />
      <path
        d="M235 145C295 145 340 195 426 195"
        stroke="#38BDF8"
        strokeWidth="3"
        strokeLinecap="round"
      />

      {/* Origin hub */}
      <circle cx="54" cy="205" r="12" fill="#1D6FEB" stroke="#E6F0FF" strokeWidth="3" />
      <rect x="26" y="226" width="76" height="24" rx="6" fill="#132D52" stroke="#3B82F6" />
      <text x="64" y="242" textAnchor="middle" fill="#E6F0FF" fontSize="11" fontWeight="600">
        Origin Hub
      </text>

      {/* Train icon node */}
      <rect x="132" y="76" width="54" height="36" rx="10" fill="#132D52" stroke="#60A5FA" strokeWidth="1.8" />
      <rect x="145" y="84" width="28" height="16" rx="4" fill="#DBEAFE" />
      <circle cx="151" cy="105" r="2.5" fill="#60A5FA" />
      <circle cx="167" cy="105" r="2.5" fill="#60A5FA" />

      {/* Flight icon node */}
      <rect x="260" y="42" width="58" height="36" rx="10" fill="#132D52" stroke="#60A5FA" strokeWidth="1.8" />
      <path
        d="M276 62L289 56L293 48L297 56L305 60L295 62L292 69L288 63L276 62Z"
        fill="#DBEAFE"
      />

      {/* Bus icon node */}
      <rect x="296" y="168" width="54" height="36" rx="10" fill="#132D52" stroke="#38BDF8" strokeWidth="1.8" />
      <rect x="307" y="175" width="32" height="14" rx="3" fill="#E0F2FE" />
      <circle cx="313" cy="195" r="2.5" fill="#38BDF8" />
      <circle cx="333" cy="195" r="2.5" fill="#38BDF8" />

      {/* Destination hub */}
      <circle cx="426" cy="112" r="11" fill="#10B981" stroke="#ECFDF5" strokeWidth="3" />
      <circle cx="426" cy="195" r="9" fill="#0EA5E9" stroke="#E0F2FE" strokeWidth="2.5" />
      <rect x="372" y="130" width="90" height="24" rx="6" fill="#132D52" stroke="#10B981" />
      <text x="417" y="146" textAnchor="middle" fill="#ECFDF5" fontSize="11" fontWeight="600">
        Recovered Dest
      </text>
    </svg>
  );
}

export function TrainServiceIllustration() {
  return (
    <svg
      viewBox="0 0 280 140"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Intercity Rail Illustration"
      style={{ width: '100%', maxWidth: '250px', height: 'auto' }}
    >
      <path d="M16 116H264" stroke="#93C5FD" strokeWidth="3" strokeLinecap="round" />
      <path d="M40 124H240" stroke="#CBD5E1" strokeWidth="2" strokeDasharray="10 8" />
      <rect x="44" y="40" width="192" height="62" rx="16" fill="#0B1F3A" />
      <path d="M196 40H220C230 40 236 48 236 58V102H196V40Z" fill="#1D6FEB" />
      <rect x="58" y="54" width="32" height="22" rx="4" fill="#DBEAFE" />
      <rect x="98" y="54" width="32" height="22" rx="4" fill="#DBEAFE" />
      <rect x="138" y="54" width="32" height="22" rx="4" fill="#DBEAFE" />
      <path d="M204 54H224L229 76H204V54Z" fill="#EFF6FF" />
      <rect x="44" y="86" width="192" height="6" fill="#60A5FA" />
      <circle cx="76" cy="108" r="7" fill="#1E3A5F" stroke="#DBEAFE" strokeWidth="2" />
      <circle cx="122" cy="108" r="7" fill="#1E3A5F" stroke="#DBEAFE" strokeWidth="2" />
      <circle cx="176" cy="108" r="7" fill="#1E3A5F" stroke="#DBEAFE" strokeWidth="2" />
      <circle cx="212" cy="108" r="7" fill="#1E3A5F" stroke="#DBEAFE" strokeWidth="2" />
    </svg>
  );
}

export function BusServiceIllustration() {
  return (
    <svg
      viewBox="0 0 280 140"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Intercity Coach Bus Illustration"
      style={{ width: '100%', maxWidth: '250px', height: 'auto' }}
    >
      <path d="M18 118H262" stroke="#93C5FD" strokeWidth="3" strokeLinecap="round" />
      <rect x="46" y="38" width="188" height="66" rx="14" fill="#132D52" />
      <rect x="46" y="84" width="188" height="8" fill="#2B82F6" />
      <rect x="60" y="50" width="36" height="24" rx="4" fill="#DBEAFE" />
      <rect x="104" y="50" width="36" height="24" rx="4" fill="#DBEAFE" />
      <rect x="148" y="50" width="36" height="24" rx="4" fill="#DBEAFE" />
      <path d="M192 50H220C224 50 226 53 226 57V74H192V50Z" fill="#EFF6FF" />
      <circle cx="88" cy="108" r="10" fill="#0B1F3A" stroke="#60A5FA" strokeWidth="3" />
      <circle cx="196" cy="108" r="10" fill="#0B1F3A" stroke="#60A5FA" strokeWidth="3" />
    </svg>
  );
}

export function FlightServiceIllustration() {
  return (
    <svg
      viewBox="0 0 280 140"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Intercity Flight Illustration"
      style={{ width: '100%', maxWidth: '250px', height: 'auto' }}
    >
      <path
        d="M26 106C82 96 142 78 250 42"
        stroke="#93C5FD"
        strokeWidth="2.5"
        strokeDasharray="6 6"
      />
      <circle cx="52" cy="40" r="10" fill="#DBEAFE" />
      <circle cx="228" cy="96" r="14" fill="#E6F0FF" />
      <g transform="translate(88, 36)">
        <path
          d="M12 42L94 20C103 18 112 22 114 28C115 33 109 38 100 40L24 56L10 64L4 60L12 42Z"
          fill="#0B1F3A"
        />
        <path d="M46 32L32 6L46 4L70 26L46 32Z" fill="#1D6FEB" />
        <path d="M52 49L44 74L56 72L72 45L52 49Z" fill="#2B82F6" />
        <circle cx="84" cy="30" r="2.2" fill="#DBEAFE" />
        <circle cx="72" cy="33" r="2.2" fill="#DBEAFE" />
        <circle cx="60" cy="36" r="2.2" fill="#DBEAFE" />
      </g>
    </svg>
  );
}
