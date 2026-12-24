'use strict';

const historySections = new Set(['anti-gaming', 'rates', 'cases']);
const section = location.hash.slice(1);
const archive = document.body.dataset.archive;
const auditDestination = historySections.has(section)
 ? 'changelog.html#'+section
 : 'reproduce.html#electrical-checks';
const destination = ({bank:'challenges.html#routing-tasks',tools:'changelog.html#routing-tools'})[archive] || auditDestination;
const redirect = new URL(destination, location.href);
const requestedLanguage = new URLSearchParams(location.search).get('lang');
if (['zh','en'].includes(requestedLanguage)) redirect.searchParams.set('lang', requestedLanguage);
location.replace(redirect.href);
