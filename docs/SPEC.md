# cachepeek: spec

**User.** Someone who changed a page and hears that people still see the old one, or who wants to know that before it happens.

## Acceptance criteria

1. Given the headers of a response, and how long ago it was fetched, it says whether a browser and a shared cache may show the old copy without asking the server, and for how long.
2. It gives every step that led there, with the section of the standard (RFC 9111) it rests on.
3. For 11 real caches it says what each did in the recorded tests most like this case, and on how many tests that rests.
4. It takes the next request into account: a reload, a sign-in, another language, a server that is down.
5. Broken or strange headers never crash it, and it says what is strange.
6. Its guesses are measured on recorded tests kept aside, against a simple rule and an existing library.

## Out of scope

Checking a live site. Service workers, the back button, and settings of a cache that override the headers. What happens after more than two requests.
