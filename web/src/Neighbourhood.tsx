import type { KeyboardEvent, MouseEvent } from 'react';
import './Neighbourhood.css';

interface Item { id: string; latitude: number; longitude: number; title: string; status: string }
interface Props { items: Item[]; latitude: number; longitude: number; onPick: (latitude: number, longitude: number) => void; onOpen: (id: string) => void }

const BOUNDS = { south: 12.9666, north: 12.9766, west: 77.5866, east: 77.6026 };
const COLORS: Record<string, string> = { open: '#d7583d', acknowledged: '#d59a28', in_progress: '#397b91', resolved: '#43856b', closed: '#68756e' };
const px = (longitude: number) => 42 + (longitude - BOUNDS.west) / (BOUNDS.east - BOUNDS.west) * 916;
const py = (latitude: number) => 618 - (latitude - BOUNDS.south) / (BOUNDS.north - BOUNDS.south) * 576;

export default function Neighbourhood({ items, latitude, longitude, onPick, onOpen }: Props) {
  function pick(event: MouseEvent<SVGSVGElement>) {
    if ((event.target as Element).closest('[data-pin]')) return;
    const box = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width * 1000;
    const y = (event.clientY - box.top) / box.height * 660;
    if (x < 42 || x > 958 || y < 42 || y > 618) return;
    onPick(BOUNDS.south + (618 - y) / 576 * (BOUNDS.north - BOUNDS.south), BOUNDS.west + (x - 42) / 916 * (BOUNDS.east - BOUNDS.west));
  }
  function openPin(event: KeyboardEvent<SVGGElement>, id: string) {
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onOpen(id); }
  }
  const sx = px(longitude), sy = py(latitude);
  return <section className="neighbourhood" aria-label="Neighbourhood map">
    <div className="neighbourhood-map-wrap">
      <svg className="neighbourhood-map" viewBox="0 0 1000 660" role="group" aria-labelledby="neighbourhood-title neighbourhood-desc" onClick={pick}>
        <title id="neighbourhood-title">Offline neighbourhood street map</title>
        <desc id="neighbourhood-desc">Schematic map with north at the top. Click the map to choose a report location. Select a report pin to open its details.</desc>
        <defs>
          <pattern id="map-grid" width="42" height="42" patternUnits="userSpaceOnUse"><path d="M42 0H0V42" fill="none" stroke="#d9e3d6" strokeWidth="1" opacity=".55" /></pattern>
          <pattern id="park-lines" width="16" height="16" patternUnits="userSpaceOnUse" patternTransform="rotate(42)"><path d="M0 0V16" stroke="#c6d9be" strokeWidth="2" opacity=".5" /></pattern>
          <filter id="pin-shadow" x="-40%" y="-30%" width="180%" height="180%"><feDropShadow dx="0" dy="3" stdDeviation="3" floodColor="#274239" floodOpacity=".22" /></filter>
        </defs>
        <rect width="1000" height="660" fill="#f1efe5" />
        <rect width="1000" height="660" fill="url(#map-grid)" />
        <path d="M-30 544 C180 496 294 543 435 486 S731 409 1030 449" fill="none" stroke="#c9e0e4" strokeWidth="38" />
        <path d="M-30 544 C180 496 294 543 435 486 S731 409 1030 449" fill="none" stroke="#a8cbd1" strokeWidth="2" strokeDasharray="7 8" />
        <path d="M74 89 Q98 64 137 78 L291 75 Q315 82 309 112 L302 190 Q294 210 264 207 L91 217 Q65 208 69 180Z" fill="#d8e6d1" stroke="#b8cdb1" strokeWidth="2" />
        <path d="M74 89 Q98 64 137 78 L291 75 Q315 82 309 112 L302 190 Q294 210 264 207 L91 217 Q65 208 69 180Z" fill="url(#park-lines)" />
        <g className="park-trees" fill="#70916b"><circle cx="104" cy="119" r="10"/><circle cx="160" cy="101" r="8"/><circle cx="230" cy="126" r="12"/><circle cx="275" cy="168" r="9"/><circle cx="123" cy="178" r="11"/><circle cx="207" cy="183" r="8"/></g>
        <g className="street">
          <path d="M0 260 C190 241 350 278 500 247 S814 225 1000 254"/><path d="M0 365 C183 394 357 347 523 375 S805 403 1000 367"/>
          <path d="M0 468 C177 450 344 485 504 462 S813 446 1000 473"/><path d="M366 0 C348 139 380 226 362 329 S374 513 358 660"/>
          <path d="M623 0 C646 132 603 236 629 342 S641 508 621 660"/><path d="M841 0 C824 135 855 245 835 347 S822 520 847 660"/>
          <path d="M134 0 C151 142 120 226 140 331 S157 522 136 660"/><path d="M0 119 C179 102 272 128 364 113 S601 93 844 117 S929 129 1000 111"/>
          <path d="M0 570 C181 552 289 577 435 557 S720 542 1000 574"/>
        </g>
        <g className="street-center">
          <path d="M0 260 C190 241 350 278 500 247 S814 225 1000 254"/><path d="M0 365 C183 394 357 347 523 375 S805 403 1000 367"/><path d="M0 468 C177 450 344 485 504 462 S813 446 1000 473"/>
          <path d="M366 0 C348 139 380 226 362 329 S374 513 358 660"/><path d="M623 0 C646 132 603 236 629 342 S641 508 621 660"/><path d="M841 0 C824 135 855 245 835 347 S822 520 847 660"/>
        </g>
        <g className="buildings">
          <path d="M405 66h71v47h-71z M487 68h92v44h-92z M665 73h65v38h-65z M755 69h58v43h-58z"/>
          <path d="M171 151h52v57h-52z M239 147h70v62h-70z M403 149h79v53h-79z M507 151h73v52h-73z"/>
          <path d="M395 287h86v48h-86z M505 291h81v45h-81z M665 292h86v45h-86z M765 291h52v46h-52z"/>
          <path d="M181 408h55v42h-55z M253 405h58v44h-58z M398 411h77v39h-77z M511 410h82v42h-82z M666 416h78v40h-78z"/>
          <path d="M400 500h77v42h-77z M511 504h82v38h-82z M664 500h77v43h-77z M759 505h66v37h-66z M882 499h69v45h-69z"/>
        </g>
        <g className="map-labels">
          <text x="190" y="141" className="place-name">MALLESHWARAM PARK</text>
          <text x="461" y="137" className="place-name">UNIVERSITY GATE</text>
          <text x="675" y="384" className="place-name">TEMPLE ROAD</text>
          <text x="119" y="306" className="road-name" transform="rotate(-3 119 306)">18TH CROSS</text>
          <text x="486" y="485" className="road-name">5TH MAIN ROAD</text>
          <text x="589" y="179" className="road-name" transform="rotate(90 589 179)">COLLEGE STREET</text>
          <text x="71" y="614" className="minor-label">WARD 12 · BENGALURU</text>
        </g>
        <g className="north-mark" aria-hidden="true"><text x="930" y="58">N</text><path d="M930 66v28"/><path d="m930 64-6 10h12z"/></g>
        <g className="scale-mark" aria-hidden="true"><path d="M828 615h82m-82-5v10m82-10v10"/><text x="850" y="607">500 m</text></g>
        <g className="location-crosshair" transform={`translate(${sx} ${sy})`} aria-label="Selected report location">
          <circle r="18"/><path d="M-27 0h54M0-27v54"/><circle r="4"/>
        </g>
        {items.filter(item => item.latitude >= BOUNDS.south && item.latitude <= BOUNDS.north && item.longitude >= BOUNDS.west && item.longitude <= BOUNDS.east).map(item => {
          const color = COLORS[item.status.toLowerCase()] ?? '#7858a3';
          return <g key={item.id} data-pin="true" className="report-pin" transform={`translate(${px(item.longitude)} ${py(item.latitude)})`} role="button" tabIndex={0} aria-label={`${item.title}, ${item.status}. Open report`} onClick={event => { event.stopPropagation(); onOpen(item.id); }} onKeyDown={event => openPin(event, item.id)} filter="url(#pin-shadow)">
            <title>{item.title} · {item.status.replaceAll('_', ' ')}</title><path d="M0 20 C-4 13-15 3-15-5a15 15 0 1 1 30 0c0 8-11 18-15 25z" fill={color} stroke="#fff" strokeWidth="3"/><circle cy="-5" r="4" fill="#fff"/><circle cy="-5" r="1.7" fill={color}/>
          </g>;
        })}
      </svg>
      <span className="map-hint">Click map to set report location</span>
    </div>
    <div className="map-legend" aria-label="Map legend">
      <span className="legend-heading">REPORT STATUS</span>
      <span><i className="legend-dot open"/>Reported</span><span><i className="legend-dot acknowledged"/>Acknowledged</span>
      <span><i className="legend-dot in-progress"/>In progress</span><span><i className="legend-dot resolved"/>Resolved</span>
      <span><i className="legend-dot other"/>Awaiting confirmation</span><span className="legend-location"><i className="legend-cross"/>Selected location</span>
    </div>
  </section>;
}
