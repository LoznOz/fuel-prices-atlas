# Find fuel

Fuel overview and Find fuel share the same remembered search. **Find fuel** opens
the search screen. **More stations** adds one complete responsive row.
Use **Edit search** after Favourites on Fuel overview, or **Change search** in Find fuel, to change fuel, location or **Within (km) radius**. Use **Use home** to return to the Home origin. **Settings** contains
Navigation preferences and source update controls.

Choose Home, a saved place, a retained station or a temporary map point. **Use
my current location** is available in Fuel overview, Find fuel and Locations on
supported HTTPS connections. On recognised local HTTP, FPA hides device
location and uses HA Home unless you select another supported location.
Changing the location keeps your selected fuel and radius.
**Test locations**, under either **Locations** or **Find fuel → Change search**,
offers public defaults including border areas. Choose location from the
Test locations dropdown in Change search to apply a temporary search. Add,
edit, delete or restore points under **Settings → Edit Locations → Test locations** in the current browser. Home and installation-wide Saved places use their existing settings.

To search around a station, choose **Station address from saved catalogue**, enter the station name,
address or suburb, and select **Find stations**. Choose a match and select
**Find fuel** to apply it. The text matches names and addresses from saved
station records, so suburb terms work when they occur in those records.
**Saved places** is a separate group in the Location dropdown with your own
saved locations. Looking up a station, searching, sorting and paging all use
local data. The card grid is spaced below the search controls. **Back** returns
to the previous FPA view and **Exit** opens the default HA dashboard. Both
controls have a visible keyboard focus indicator.

**Nearest** sorts by unrounded straight-line distance, then exact price.
**Cheapest** sorts by exact price, then distance. Remaining ties use station name
and stable source/station/fuel keys. Display rounding does not change the order.
Distances are not road distances, and Directions opens your chosen maps app.

Eligible providers share one ranking across borders. The card grid fits columns
to the available width. A phone viewport starts with two responsive rows; tablet
and desktop viewports start with one. **More stations** adds one row at the
current width. The final row may be short. Resizing adapts the grid. Each card keeps distance
at the top right and the price and unit together at the bottom.

**Favourites** sits beside **Nearest** and shows up to five station and fuel
combinations, each using its own saved fuel. Add or remove one from station
details, or manage the list in Settings. In **Stats**, administrators can
select **Add favourite** after the collection loads. **Manage favourites**
appears after the first saved favourite and disappears after the last removal.
Stats also shows observed history and area price monitor results. **Today**
and **Tomorrow** appear when an eligible retained next-day price exists for
the selected fuel, search area and radius. Today and Tomorrow preserve search
criteria and ordering. The panel distinguishes expected publication from a
confirmed cached price and shows the effective time for the latter. Published
following-day prices carry a purple **Tomorrow** label. Current WA prices are shown
without a Daily badge. The expected-publication notice uses the Perth date and
time and the established 2:30 pm Perth threshold. The Sydney equivalent is 5:30 pm
during daylight saving and 4:30 pm during standard time.
Choosing a period reads the local cache.

Tap a card or activate its Station details button with the keyboard to see
the address, a reported phone number and source evidence. Press and hold for
about half a second and release, or use the arrow, to open the preferred maps
app. The arrow is a keyboard-accessible link when station coordinates are
verified. Station details explains when directions are unavailable.

An ordinary background refresh keeps eligible displayed prices while Home
Assistant checks the cache. Expired prices leave the display at their deadline.
If a read fails, the panel shows a retry message. A genuine zero-match result
suggests changing the search criteria.

Cards retain source attribution and mandatory notices. Use **Appearance &
display** in Settings for heading colours and optional jurisdiction borders.
A reliably identified Home jurisdiction is highlighted by default. Source text
and status indicators remain available alongside colours.

Saved prices keep their original retrieval and source timestamps. Expired prices
are excluded from current results; historical views are labelled. Provisional
prices have unresolved interpretation details. Every 24-hour delayed-publication
price carries a red clock and **24h delayed** by default. Station details explains the
delay. Publication class is separate from acquisition age.
**Live pump price & availability
are not confirmed.** Station details shows useful facts, with original evidence
under Advanced / Technical diagnostics. Optional attribution and licence links
start collapsed. Mandatory result notices remain visible in their result
collection, including when Help is closed. Identical notices from the same
source appear once per displayed collection with their source link.

Results depend on the provider data available to your installation. They do not
confirm actual pump prices, availability, surveyed coordinates or complete
provider coverage. NSW/ACT admission can reject a response when previously
observed station and fuel pairs disappear.

[Configuration](CONFIGURATION.md) explains HA Home compatibility, Saved places
and device isolation. [Area price monitors](ENTITIES.md) keep independent fixed
targets; changing this search never silently retargets their HA sensors.

FPA is for personal, non-commercial use within your own authorised Home Assistant
installation, subject to each source's conditions. Software distribution gives
no permission to redistribute fuel data.

## FPA compact views

Fuel overview and Find fuel both offer Cheapest, Nearest and Favourites, including
an empty-state action. Favourite distances follow the current valid search
origin; missing origins show no pin/dash. Tap a card for compact Station details,
its arrow for the preferred app, or hold the card to navigate. Technical source
time interpretations are under Source details & diagnostics. Required legal
notices remain visible. Stats opens Favourites and Area price monitors first;
observed history and State Price Overview expand separately. History uses actual
observations and recorded gaps. Source colours identify the represented source,
not stock, price quality or endorsement.

FPA formats ordinary timestamps using your Home Assistant language, clock and
local-or-server time-zone preferences, with the HA instance settings as a
fallback. FuelWatch publication notices show that preferred time and, when it
differs, also identify the equivalent Perth time. Original
aware ISO values and unverified source-time text remain available as evidence.
When a source time has no verified zone, station details retain its stated clock
time, include seconds and label the zone as unverified or inferred; they do not
convert it as a confirmed instant. A price marked **Unusual price** differs strongly from a
sufficient nearby same-provider/fuel/day/temporal group. It remains visible and in
the same exact-price ranking; the flag does not establish that the provider is
wrong. Sparse groups remain unassessed. Delayed prices retain their separate warning.

Favourite history shows the stored 28/90-day window. Tap/click or keyboard-focus a
point for its details. Valid observations connect across ordinary refresh intervals;
only an evidenced unavailable episode creates a new gap. Older recorded gaps are
retained and are not retrospectively assigned a cause.

## Map selection

Add/Edit test locations and Temporary map point share HA map selection. Tap or
move the marker, give a saved test point a name and explicitly Save. **Search
saved station names or addresses** accepts station, address and suburb words in eligible local
records. Select its station point and adjust the marker for a different point.
When there are more matching stations than the list shows, FPA says the results
are limited; refine the search or select a point on the map.
This lookup makes no provider request or external geocoder call. If there is no
match, select on the map. Manual latitude/longitude entry is not required.

Use current location requests one fresh fix on a secure connection,
subject to permission, age and accuracy checks. Denial, unavailable location or
an imprecise fix leaves map selection available. Help and Back appear at the
top-right of location dialogs. Back or Cancel returns to the originating screen.
If the name or selected point changed, choose Save changes, Discard changes or
Continue editing. Save validates and persists first; Discard leaves the saved
location unchanged. Fixed Home is unaffected. Find station matches local station
names and addresses, including suburbs; it is not a general residential geocoder.
