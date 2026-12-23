# Schema type map

Sources: https://schema.org (types and properties), Google's Search Gallery https://developers.google.com/search/docs/appearance/structured-data/search-gallery (which types earn rich results today), and Google's general guidelines https://developers.google.com/search/docs/appearance/structured-data/sd-policies. The gallery changes: re-check it before promising a rich result. Bing documents its support at https://www.bing.com/webmasters/help/marking-up-your-site-with-structured-data-3a93e731.

## Page type to Schema.org type

| Page shows | Type | Key properties (only when real and visible) | Google rich result |
|------------|------|---------------------------------------------|--------------------|
| The site's publisher | `Organization` (or a subtype such as `LocalBusiness`, `OnlineStore`), `Person` for personal sites | `name`, `url`, `logo`, `sameAs`, `contactPoint`, `address` | Logo and knowledge panel signals |
| The site itself | `WebSite` | `name`, `url`, `publisher` (`@id`) | Site name in results |
| Blog post, news, guide | `Article`, `BlogPosting`, `NewsArticle` | `headline`, `image`, `datePublished`, `dateModified`, `author` (`Person` or `Organization` with `url`) | Article enhancements |
| Physical or digital product for sale | `Product` with `Offer` | `name`, `image`, `description`, `sku`, `gtin`, `brand`, `offers.price`, `offers.priceCurrency`, `offers.availability`; `aggregateRating` and `review` only with real reviews | Product snippets, merchant listings |
| Product information without sale (a spec page) | `Product` without `offers` | `name`, `image`, `brand`, `additionalProperty` (`PropertyValue`) | Limited; still useful for understanding |
| Software, app, SaaS | `SoftwareApplication` (`WebApplication`, `MobileApplication`) | `name`, `operatingSystem`, `applicationCategory`, `offers` (price may be 0) | Software app (requires rating or review data for the rich result) |
| Event | `Event` (and subtypes) | `name`, `startDate`, `location` or `eventAttendanceMode`, `eventStatus`, `organizer`, `offers` | Event experience |
| Recipe | `Recipe` | `name`, `image`, `recipeIngredient`, `recipeInstructions`, `totalTime`, `recipeYield`, `nutrition` | Recipe |
| Course | `Course` | `name`, `description`, `provider` | Course list carousels (check gallery) |
| Job ad | `JobPosting` | `title`, `description`, `datePosted`, `hiringOrganization`, `jobLocation`, `validThrough` | Job experience |
| Local business page | `LocalBusiness` subtype | `name`, `address`, `geo`, `openingHoursSpecification`, `telephone` | Local business details |
| Person profile, author page | `ProfilePage` with `mainEntity` `Person` | `name`, `image`, `sameAs`, `jobTitle` | Profile page (forums and creator sites) |
| Forum thread, community Q and A | `DiscussionForumPosting`, `QAPage` with `Question` and `Answer` | `text`, `author`, `datePublished`, `answerCount`, `acceptedAnswer` | Discussions and forums, Q and A |
| Dataset | `Dataset` | `name`, `description`, `license`, `creator`, `distribution` | Dataset search |
| Glossary term | `DefinedTerm` in a `DefinedTermSet` | `name`, `description`, `inDefinedTermSet`, `termCode` | None; aids understanding |
| Video page | `VideoObject` | `name`, `thumbnailUrl`, `uploadDate`, `contentUrl` or `embedUrl`, `duration` | Video results, key moments |
| Image with licensing | `ImageObject` | `contentUrl`, `license`, `acquireLicensePage`, `creator` | Image metadata (licensable badge) |
| Vacation rental | `VacationRental` | per Google docs | Vacation rentals (partners) |
| Visible FAQ list | `FAQPage` | `mainEntity` of `Question` with `acceptedAnswer` | Only for well-known government and health sites since 2023 |
| Step-by-step guide | `HowTo` | `step` | Rich result retired in 2023; markup optional |
| Breadcrumb trail | `BreadcrumbList` | `itemListElement` of `ListItem` with `position`, `name`, `item` | Breadcrumb in results |
| Paywalled article | `Article` with `isAccessibleForFree: false` and `hasPart` (`WebPageElement`, `cssSelector`) | | Avoids being treated as cloaking |

Retired or restricted (do not promise rich results): `HowTo` (2023), `FAQPage` (limited in 2023, no longer shown since May 7, 2026), practice problems (January 2026), sitelinks search box via `WebSite.potentialAction` (2024), and several types Google phased out in 2025 such as Course info, Claim review, Estimated salary, Learning video, Special announcement, and Vehicle listing. Check the gallery for the current list.

## Rules

- JSON-LD is Google's recommended format. One graph per page can hold several nodes (`"@graph": [...]`).
- Mark up only content visible on the page. Hidden or contradicting markup can earn a manual action.
- Self-serving reviews: `LocalBusiness` and `Organization` reviews of themselves on their own site are not eligible for review snippets.
- Required properties decide eligibility for a rich result; recommended properties improve it. Missing recommended properties are warnings, not errors.
- Use absolute URLs and ISO 8601 dates (`2026-03-04`, `PT30M` for durations).
- Escape `<` in serialized JSON (`<`) so data cannot close the script tag.

## @id graph pattern

```json
{
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "Organization", "@id": "https://example.com/#organization", "name": "Example", "url": "https://example.com/", "logo": "https://example.com/logo.png" },
    { "@type": "WebSite", "@id": "https://example.com/#website", "url": "https://example.com/", "name": "Example", "publisher": { "@id": "https://example.com/#organization" } },
    { "@type": "Product", "@id": "https://example.com/batteries/cr2032#product", "name": "CR2032", "brand": { "@type": "Brand", "name": "Example" } }
  ]
}
```
