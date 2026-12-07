import i18n from '../i18n'

// Canonical rejection-reason identifiers -> human-readable display labels
// (translations under rejectionReasons.<code>).
//
// The canonical codes come straight from the backend and must stay
// machine-readable there — this table is presentation-only, used solely to
// render the Compétences page's rejection reasons. Codes mirror:
//   - src/pipeline/filter.py's _FILTER_CHECKS reason codes (location, remote,
//     work_mode, seniority, published_age, salary, title_keywords)
//   - src/requirements/models.py's HardRejectionReason.type values
//     (education, experience, principal_skill, mandatory_skill,
//     mandatory_secondary_skill)
const REJECTION_REASON_CODES = new Set([
  'location', 'posting_language', 'distance', 'remote_policy', 'remote', 'work_mode', 'seniority', 'published_age',
  'salary', 'title_keywords', 'contract_type',
  'education', 'experience', 'principal_skill', 'mandatory_skill', 'mandatory_secondary_skill', 'career_level',
])

/**
 * French label for a canonical rejection-reason code (e.g. "title_keywords" ->
 * "Mots-clés du titre"). Any code not in the table above ("unknown", a new
 * backend code) reads "Autre motif": the app is French-only (issue #345 F2).
 */
export function rejectionReasonLabel(detail: string): string {
  if (REJECTION_REASON_CODES.has(detail)) return i18n.t(`rejectionReasons.${detail}`)
  return i18n.t('rejectionReasons.other')
}
