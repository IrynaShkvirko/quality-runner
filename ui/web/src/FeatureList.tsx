/*
 * The features that have documents, to search and pick: recent ones first, older ones folded.
 */
import { useState } from 'react';
import type { DocumentEntry } from './api';
import { formatRelative } from './RunRow';

/** A feature that changed within this long is recent. */
export const RECENT_DAYS = 30;

/** The entry for files of no one feature. */
export const OTHER = '';

export interface Feature {
  name: string;
  title: string;
  cases: number;
  bugs: number;
  /** When its newest file changed, ISO 8601. */
  modified: string;
}

export const featuresOf = (entry: DocumentEntry): string[] => (entry.features?.length ? entry.features : [OTHER]);

/** Every feature of `documents`, which come newest first; the files of no one feature are last. */
export function featureRows(documents: DocumentEntry[]): Feature[] {
  const names = [...new Set(documents.flatMap(featuresOf))].sort((a, b) => Number(a === OTHER) - Number(b === OTHER));
  return names.map((name) => {
    const own = documents.filter((entry) => featuresOf(entry).includes(name));
    const count = (ids: (entry: DocumentEntry) => string[] | undefined) => new Set(own.flatMap((entry) => ids(entry) ?? [])).size;
    return {
      name,
      title: own.find((entry) => entry.titles?.[name])?.titles?.[name] ?? '',
      cases: count((entry) => entry.cases),
      bugs: count((entry) => entry.bugs),
      modified: own[0]?.modified ?? '',
    };
  });
}

export const named = ({ name, title }: Feature): string => (name === OTHER ? 'Shared files' : title ? `${name} · ${title}` : name);

const many = (count: number, word: string): string => (count ? `${count} ${word}${count === 1 ? '' : 's'}` : '');

interface FeatureListProps {
  features: Feature[];
  selected: string;
  onPick: (name: string) => void;
}

export function FeatureList({ features, selected, onPick }: FeatureListProps) {
  const [query, setQuery] = useState('');
  const [unfolded, setUnfolded] = useState<boolean | null>(null);
  const now = new Date();
  const wanted = query.trim().toLowerCase();
  const found = features.filter((feature) => feature.name !== OTHER && named(feature).toLowerCase().includes(wanted));
  const recent = found.filter((feature) => now.getTime() - Date.parse(feature.modified) <= RECENT_DAYS * 86_400_000);
  const older = found.filter((feature) => !recent.includes(feature));
  const shared = features.find((feature) => feature.name === OTHER);
  // A search shows what it finds; so does an older feature that is open, and a list with nothing recent.
  const open = wanted !== '' || (unfolded ?? (recent.length === 0 || older.some((feature) => feature.name === selected)));

  const row = (feature: Feature) => {
    const facts = [many(feature.cases, 'case'), many(feature.bugs, 'bug'), feature.modified ? formatRelative(new Date(feature.modified), now) : ''];
    return (
      <li key={feature.name}>
        <button type="button" className="feature" aria-current={feature.name === selected} onClick={() => onPick(feature.name)}>
          <span className="feature-name">{named(feature)}</span>
          {feature.name === OTHER ? null : <span className="feature-facts">{facts.filter(Boolean).join(' · ')}</span>}
        </button>
      </li>
    );
  };

  return (
    <>
      <nav className="feature-list" aria-label="Features">
        <input aria-label="Search features" placeholder="Search key or title" value={query} onChange={(event) => setQuery(event.target.value)} />
        {recent.length ? (
          <>
            <h2>Last {RECENT_DAYS} days</h2>
            <ul>{recent.map(row)}</ul>
          </>
        ) : null}
        {older.length ? (
          <>
            <h2>
              <button type="button" aria-expanded={open} onClick={() => setUnfolded(!open)}>
                Older <span className="count">{older.length}</span>
              </button>
            </h2>
            {open ? <ul>{older.map(row)}</ul> : null}
          </>
        ) : null}
        {wanted && !found.length ? <p className="note">No feature matches.</p> : null}
        {shared ? <ul className="feature-shared">{row(shared)}</ul> : null}
      </nav>
      {/* In a narrow window the list is this one control. */}
      <select className="feature-select" aria-label="Feature" value={selected} onChange={(event) => onPick(event.target.value)}>
        {features.map((feature) => (
          <option key={feature.name} value={feature.name}>
            {named(feature)}
          </option>
        ))}
      </select>
    </>
  );
}
