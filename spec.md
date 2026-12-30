# Colombo — GPS Isometric City Game
## Product & Functional Specification

**Status:** Initial product specification  
**Platform:** Browser-based, cross-device web application  
**Initial geographical scope:** Colombo, Sri Lanka  
**Game type:** Persistent multiplayer location-based city-building, exploration and economic strategy game

---

# 1. Product Vision

Build a persistent multiplayer game set in a stylised, isometric representation of Colombo, Sri Lanka.

The game combines:

- Real-world geographical exploration using GPS.
- Virtual property acquisition and ownership.
- Economic management and property development.
- Property deterioration and maintenance.
- Riddles, puzzles and location-based challenges.
- Player-created communities called town-halls.
- Territorial influence and neighbourhood competition.
- Daily and longer-term player objectives.

The game world should feel like a living city that players can explore, invest in, develop and collectively influence.

It should not simply be a Monopoly clone with GPS functionality. Property ownership is only one component of a larger ecosystem involving exploration, community-building, economic strategy and discovery.

The game should be accessible through a web browser on desktop and mobile devices.

# 2. Core Design Principles

1. **Real-world geography matters.** The game world represents actual Colombo geography, and physical visits unlock meaningful game interactions.
2. **The game world is persistent.** Property ownership, town-halls, player progression and the economy continue independently of individual play sessions.
3. **Multiple play styles are viable.** Players should be able to progress through exploration, puzzles, property investment, maintenance and community participation.
4. **Ownership has consequences.** Properties generate economic benefits but also deteriorate and require maintenance.
5. **Communities create collective power.** Players can establish town-halls and pool resources to pursue objectives beyond individual capabilities.
6. **Privacy is fundamental.** Precise player location should only be used when required for gameplay. Continuous location tracking and permanent movement histories are not required.
7. **The city should be recognisable.** The isometric map should preserve the geographical relationships between real locations while allowing artistic and gameplay-oriented simplification.
8. **The economy must remain balanced.** Early adopters and wealthy players should not permanently prevent new players from participating meaningfully.

# 3. The Game World

## 3.1 Isometric Colombo Map

The primary game interface is an interactive isometric map representing Colombo.

The map should be a stylised, illustrated city rather than a literal 3D reconstruction.

It should contain:

- Roads and intersections.
- Real-world landmarks.
- Commercial districts.
- Residential areas.
- Parks and recreational locations.
- Fictional buildings and locations.
- Player-owned properties.
- Town-halls and their territories.
- Discoverable points of interest.

The map should be visually coherent and use reusable graphical assets.

Buildings, roads, parks and other geographical elements should be rendered using a consistent isometric visual style.

## 3.2 Geographic Transformation

Real-world GPS coordinates must correspond to positions in the isometric game world.

The transformation pipeline should be:

1. Receive latitude and longitude.
2. Project geographic coordinates into a suitable local metric coordinate system.
3. Transform projected coordinates into game-world coordinates.
4. Apply isometric projection.
5. Apply map scaling and offsets for rendering.

The transformation must be deterministic so that a given real-world location always maps to the same game-world location.

The visual map does not need to preserve the exact physical footprint of buildings. It must, however, preserve relative geographical positions and recognisable relationships between locations.

The system should support separate visual and geographic representations of properties.

## 3.3 Real and Fictional Locations

The game world contains two types of locations.

**Real-world locations**

Examples include:

- One Galle Face.
- Galle Face Green.
- Independence Square.
- Colombo Fort.
- Pettah.
- Colombo City Centre.
- Majestic City.
- Other recognisable Colombo landmarks and locations.

Real landmarks should generally have significantly higher acquisition prices and prestige than ordinary properties.

**Fictional locations**

These are imaginary buildings and facilities integrated into the real-world map.

Examples:

- Residential buildings.
- Commercial buildings.
- Research facilities.
- Community centres.
- Markets.
- Transport hubs.
- Power stations.
- Recreational facilities.

Fictional properties should provide meaningful economic and strategic alternatives to expensive real-world landmarks.

Some fictional properties may provide special benefits to nearby properties or game activities.

# 4. Player Accounts and Progression

## 4.1 Player Identity

Players should be able to participate without exposing their real-world identity.

The game should support anonymous or pseudonymous player identities.

A player profile should contain:

- Unique internal player identifier.
- Display name or alias.
- Seed-point balance.
- Owned properties.
- Town-hall membership.
- Completed challenges.
- Active and completed tasks.
- Progression and achievements.

Real-world identity should not be required for ordinary gameplay.

## 4.2 Starting Resources

Every new player receives an initial amount of seed points.

Seed points are the primary in-game currency.

They are used for:

- Purchasing properties.
- Creating town-halls.
- Joining town-halls.
- Property maintenance.
- Property development.
- Other game activities.

The initial allocation must be configurable.

The game should provide enough starting resources for players to participate immediately without allowing them to acquire major landmarks from the beginning.

# 5. Property System

Property ownership is a central game mechanic.

Every property should have three independent dimensions:

1. Economic value.
2. Territorial influence.
3. Prestige.

## 5.1 Property Attributes

Each property should support the following attributes:

- Unique property identifier.
- Name.
- Description.
- Property category.
- Real or fictional classification.
- Geographic coordinates.
- Isometric map coordinates.
- Acquisition price.
- Current condition.
- Structural integrity.
- Appearance or attractiveness.
- Utility or economic productivity.
- Influence radius.
- Prestige value.
- Development level.
- Maintenance requirements.
- Ownership information.

Property categories and their associated characteristics should be configurable.

## 5.2 Acquisition

Players can acquire available properties using seed points.

Acquisition should be subject to:

- Property availability.
- Sufficient player or town-hall balance.
- Any applicable location verification requirement.
- Game-specific acquisition rules.

High-value real landmarks should require significant progression and investment.

Property ownership is persistent. A player does not need to remain physically present at a property after acquiring it.

## 5.3 Economic Ownership

Owned properties can generate points over time.

Economic productivity should depend on factors such as:

- Property category.
- Property value.
- Condition.
- Development level.
- Applicable neighbourhood bonuses.
- Other game modifiers.

Property income should be calculated by the backend, not by the client.

The economic model should support configurable income rates and balancing parameters.

## 5.4 Territorial Influence

Every property has an influence radius.

Influence represents the property's ability to affect surrounding game activities.

Examples of influence effects:

- Neighbourhood bonuses.
- Increased value or productivity of nearby properties.
- Influence over local game activities.
- Contribution towards a town-hall's territorial strength.
- Access to certain location-based opportunities.

Influence should vary according to property category, condition and development.

Large landmarks should generally have greater influence than ordinary properties.

Overlapping influence zones are allowed.

Where multiple owners influence the same area, the game should calculate influence strength rather than automatically transferring ownership.

Owning a property does not grant real-world authority over the physical location or its surrounding public space.

## 5.5 Prestige

Prestige represents the significance of a property independently of its profitability.

Major landmarks should have particularly high prestige.

Prestige can contribute towards:

- Player achievements.
- Town-hall reputation.
- Leaderboards.
- Special game unlocks.
- Other prestige-based progression systems.

## 5.6 Property Depreciation

All properties deteriorate over time.

Properties should gradually lose condition due to simulated structural problems and physical degradation.

Different property categories should have different deterioration rates.

Examples:

- Historical landmarks: relatively slow deterioration, expensive restoration.
- Commercial buildings: moderate deterioration.
- Residential properties: configurable deterioration.
- Parks and recreational locations: environmental degradation.
- Fictional infrastructure: category-specific degradation.

Property condition should influence:

- Economic productivity.
- Prestige.
- Territorial influence.
- Eligibility for certain upgrades or activities.

Suggested condition states:

- Excellent.
- Good.
- Worn.
- Damaged.
- Derelict.

The deterioration system must be gradual and predictable.

It should not excessively punish players who are temporarily inactive.

## 5.7 Maintenance and Restoration

Owners must be able to spend seed points to maintain and restore properties.

Maintenance actions should improve property condition and prevent further economic degradation.

Certain advanced restoration activities may require completing puzzles or obtaining special collectibles.

The system should support:

- Routine maintenance.
- Structural repairs.
- Restoration.
- Appearance improvements.
- Condition-dependent upgrade restrictions.

## 5.8 Property Development

Properties should support development and upgrades.

Development can improve economic productivity, prestige or influence.

The development system should be configurable by property category.

Reusable visual assets should represent development stages. The initial implementation should not require unique artwork for every building.

## 5.9 Ownership Types

Properties may be owned by:

- Individual players.
- Town-halls.

Town-hall-owned properties are collective assets.

Their ownership belongs to the town-hall entity rather than being divided into individual legal or economic shares between members.

The game should preserve the distinction between property ownership, territorial influence and town-hall affiliation.

# 6. Town-Hall System

Town-halls are player-created communities with a physical location and a shared treasury.

They are intended to become an important social and strategic component of the game.

## 6.1 Town-Hall Creation

Players can establish a town-hall by paying a configurable seed-point fee.

A town-hall should have:

- Unique identifier.
- Name.
- Founder.
- Members.
- Physical location.
- Territory radius.
- Shared treasury.
- Reputation or influence.
- Collective properties.
- Creation date.
- Membership and governance settings.

The town-hall should be represented visually on the isometric map.

## 6.2 Territory

Every town-hall establishes a territory around its physical location.

Territory is represented by a configurable geographic radius.

Town-hall territory should be visible on the game map.

Territory provides a geographical identity for the community and may contribute to local influence and neighbourhood bonuses.

Town-halls should have configurable expansion limits.

Expansion may depend on:

- Membership.
- Treasury contributions.
- Collective achievements.
- Influence.
- Other progression requirements.

Town-halls must not be able to claim unlimited territory simply by spending currency.

Overlapping territories should be supported, with appropriate competition and influence calculations.

## 6.3 Membership

Other players can discover town-halls when physically entering their territory.

Players should be able to join a town-hall by paying a configurable membership fee.

Joining should establish an affiliation between the player and the town-hall.

Membership rules should be configurable.

Members should be able to:

- View town-hall information.
- View the shared treasury.
- Contribute seed points.
- Participate in collective activities.
- Benefit from applicable town-hall bonuses.
- Participate in future governance features.

## 6.4 Shared Treasury

Every town-hall has a shared treasury.

The treasury receives:

- Membership fees.
- Voluntary contributions.
- Collective challenge rewards.
- Other applicable income.

The treasury can be used to:

- Purchase expensive properties.
- Develop collective properties.
- Maintain collective properties.
- Expand town-hall territory.
- Fund collective projects.

The treasury must be separate from individual player balances.

All treasury transactions should be recorded and auditable within the game.

## 6.5 Collective Property Ownership

Town-halls can purchase properties collectively.

The town-hall becomes the owner of the property.

Members receive benefits through their membership and participation rather than individual fractional property ownership.

Future versions may introduce voting, treasury spending approvals and additional governance features.

## 6.6 Town-Hall Communication

Players physically occupying a town-hall's proximity radius should be able to initiate a local group chat.

This feature should encourage real-world gatherings and interaction.

Two communication contexts should be supported conceptually:

- Town-hall member communication.
- Local gathering communication for players physically present in the town-hall radius.

Local gathering chat should require current proximity verification.

Precise location sharing must not be exposed to other players by default.

Temporary, explicit consent-based location sharing may be introduced for group activities.

# 7. GPS and Location-Based Gameplay

Physical exploration is an important part of the game.

GPS should be used to verify meaningful gameplay actions.

Examples:

- Discovering a property.
- Acquiring a location-dependent property.
- Completing a location-specific puzzle.
- Discovering a town-hall.
- Joining a town-hall.
- Entering a local gathering area.

## 7.1 Location Verification

The application should request location permissions only when necessary.

The backend should verify location-dependent actions using submitted location evidence and configurable proximity thresholds.

The system should account for:

- GPS accuracy.
- Location uncertainty.
- Spoofing attempts.
- Repeated action attempts.
- Impossible movement.
- Abuse of location-dependent rewards.

The client must never be trusted as the sole authority for location-dependent game decisions.

## 7.2 Privacy

The game should not require continuous GPS tracking.

Permanent movement histories should not be collected.

The system should retain the game event resulting from a verified visit rather than a continuous record of the player's movements.

Players must explicitly consent to any temporary location sharing.

Location sharing should be optional, time-limited and revocable.

The game must not expose a player's precise location to other players without consent.

# 8. Puzzle and Riddle System

Puzzles are an alternative method of earning seed points and progressing through the game.

They should be distributed across the game world.

## 8.1 Puzzle Categories

Support multiple puzzle types:

- Geographic clues.
- Landmark identification.
- Historical questions.
- Observation-based challenges.
- Location-specific riddles.
- Multi-location puzzle chains.
- Community puzzles.
- Hidden fictional location discovery.

## 8.2 Puzzle Interaction

A player should be able to discover a puzzle through the map or an exploration activity.

Some puzzles should require physical presence at a location.

Other puzzles may be completed remotely.

Puzzle completion can reward:

- Seed points.
- Collectibles.
- Achievements.
- Access to hidden locations.
- Special property opportunities.
- Other progression rewards.

## 8.3 Puzzle Chains

Support puzzles that form multi-stage sequences.

For example:

1. A clue directs the player to Colombo Fort.
2. Solving the first puzzle reveals a second clue.
3. The second clue directs the player to Pettah.
4. Completing both reveals a hidden fictional property.

Puzzle content should be managed independently of the core game implementation.

The system should support adding, updating and scheduling puzzles without requiring application changes.

# 9. Daily Tasks and Objectives

Every player receives a set of tasks to complete.

Tasks are intended to provide ongoing direction and encourage different styles of gameplay.

## 9.1 Task Categories

Examples include:

- Visit two undiscovered locations.
- Solve a puzzle.
- Maintain a property.
- Contribute points to a town-hall.
- Explore a new neighbourhood.
- Complete a location-specific challenge.
- Interact with another player's property.

## 9.2 Task Lifecycle

Tasks should support:

- Generation.
- Assignment.
- Acceptance.
- Progress tracking.
- Completion.
- Reward allocation.
- Expiration, where applicable.
- Backlogging.

## 9.3 Backlog

Players should be able to retain unfinished tasks for later completion.

The system should support a configurable limit on active or backlogged tasks.

Tasks may be categorised as:

- Daily tasks.
- Weekly tasks.
- Long-term objectives.

Some tasks may expire, while others remain available indefinitely.

Players should receive seed points or other rewards upon successful completion.

Task generation should support player progression and activity diversity.

# 10. Game Economy

Seed points are the primary currency.

The game economy must support both sources and sinks of currency.

## 10.1 Sources of Currency

- Puzzle rewards.
- Daily task rewards.
- Weekly task rewards.
- Property income.
- Community achievements.
- Special events.
- Other gameplay rewards.

## 10.2 Currency Sinks

- Property purchases.
- Property maintenance.
- Property restoration.
- Property development.
- Town-hall creation.
- Town-hall membership.
- Town-hall expansion.
- Other game activities.

## 10.3 Economic Balance

The economy should prevent uncontrolled currency inflation.

The system should support:

- Configurable acquisition prices.
- Configurable property income.
- Configurable depreciation rates.
- Configurable maintenance costs.
- Configurable reward amounts.
- Treasury limits.
- Property availability constraints.
- New-player progression opportunities.

The economy should not permanently favour early adopters.

# 11. Additional Gameplay Opportunities

The architecture should allow future introduction of the following systems without requiring major changes to the core domain model.

## 11.1 Collectibles

Players can discover and collect virtual items distributed throughout Colombo.

Collectibles may represent:

- Historical artefacts.
- City memorabilia.
- Fictional objects.
- Special event items.

Collections can unlock rewards and achievements.

## 11.2 Construction Projects

Town-halls may pool resources to construct fictional infrastructure.

Projects can take time to complete and provide benefits to surrounding game areas.

## 11.3 City Events

Temporary city-wide or neighbourhood-specific events.

Examples:

- Festivals.
- Economic booms.
- Restoration drives.
- City-wide scavenger hunts.
- Community competitions.

## 11.4 Player-Created Businesses

A future feature may allow players to establish fictional businesses on properties.

Businesses may introduce additional economic strategies and interactions.

# 12. User Experience

The isometric map should be the primary interface.

The experience should be mobile-friendly while also supporting desktop browsers.

Important interface areas:

- Main city map.
- Player profile and wallet.
- Property details.
- Property management.
- Town-hall details.
- Task list.
- Puzzle interface.
- Notifications.
- Leaderboards.
- Settings and privacy controls.

Players should be able to select a building or location on the map and inspect its details.

Property information should include ownership, condition, economic value, influence and available actions.

The map should support navigation, zooming and selection without becoming difficult to use on smaller screens.

# 13. Technical Architecture Guidance

The game should be designed as a persistent, server-authoritative multiplayer application.

## 13.1 Core Components

Separate the system into the following conceptual areas:

**Game World Renderer**
- Renders the isometric map.
- Displays properties, buildings, territories and points of interest.
- Handles map navigation and interaction.
- Converts game-world coordinates into rendered positions.

**Geographic Engine**
- Handles geographic projections.
- Converts GPS coordinates into game-world coordinates.
- Supports proximity calculations.
- Supports geofence and location verification.

**Game Backend**
- Player accounts.
- Property ownership.
- Property economy.
- Depreciation and maintenance.
- Town-halls.
- Treasury transactions.
- Tasks.
- Puzzles.
- Progression and achievements.

**Game Content Management**
- Properties.
- Landmarks.
- Fictional locations.
- Puzzles.
- Tasks.
- Events.
- Configurable economic parameters.

## 13.2 Server Authority

All important game state must be authoritative on the backend.

The client must not independently determine:

- Property ownership.
- Currency balances.
- Property income.
- Property condition.
- Town-hall treasury balances.
- Puzzle rewards.
- Task completion rewards.
- Location-dependent acquisition eligibility.

All currency transactions should be atomic and protected against duplicate processing.

## 13.3 Persistent World

The game world is shared by all players.

Property ownership and town-hall state must persist across sessions.

Economic progression should continue even when individual players are offline.

Time-dependent systems such as depreciation and income should use server-side timestamps.

Avoid requiring continuous client connections or GPS updates for the game economy to function.

## 13.4 Geographic Data and Rendering

Store real-world coordinates separately from isometric display coordinates.

Use a consistent geographic projection for Colombo.

The map should support manually curated geographical data and fictional locations.

The rendering implementation should favour reusable assets and data-driven placement.

The renderer should be replaceable without changing the core game domain model.

## 13.5 Configurability

Game-balancing values should be configurable rather than hardcoded.

This includes:

- Starting seed points.
- Property prices.
- Property income.
- Depreciation rates.
- Maintenance costs.
- Influence radii.
- Town-hall creation fees.
- Membership fees.
- Treasury limits.
- Task rewards.
- Puzzle rewards.
- GPS verification thresholds.

# 14. Initial MVP Scope

The first playable release should focus on proving the central gameplay loop.

### Required

1. Persistent multiplayer game world.
2. Isometric Colombo map.
3. Geographic-to-isometric coordinate transformation.
4. Real and fictional properties.
5. Player profiles and seed-point balances.
6. Property acquisition.
7. Basic property income.
8. Property depreciation.
9. Property maintenance.
10. GPS-based location verification.
11. Riddles and puzzles.
12. Daily tasks and backlog.
13. Town-hall creation.
14. Town-hall membership.
15. Shared town-hall treasury.
16. Collective property ownership.
17. Basic territorial influence.

### Defer until later

- Full town-hall governance and voting.
- Complex player-created businesses.
- Advanced construction projects.
- Extensive collectible systems.
- Sophisticated city-wide events.
- Real-time proximity chat.
- Advanced player trading and auctions.
- Complex economic simulations.

The initial implementation should not attempt to build every possible gameplay system.

# 15. Important Product Constraints

1. The game must remain playable without continuous GPS tracking.
2. Location permissions should be requested contextually.
3. The system should not collect permanent player movement histories.
4. Players should not need to disclose real-world identities.
5. Property ownership must not imply actual control over physical public spaces.
6. The game must remain useful for players who cannot visit Colombo every day.
7. The economy must support new-player participation.
8. Property deterioration must not make occasional inactivity excessively punitive.
9. The isometric map must preserve meaningful geographical relationships.
10. Real-world exploration should be designed around accessible, safe public locations. Players should never be required to enter private premises or unsafe areas to complete essential gameplay.

# 16. Implementation Approach

Before implementing the complete game, establish the core domain model and prove the most technically important elements.

Recommended implementation milestones:

**Milestone 1 — Geographic and visual foundation**
- Establish the Colombo geographic coordinate system.
- Implement the GPS-to-isometric transformation.
- Render a small section of Colombo.
- Add a handful of real and fictional properties.
- Support map navigation and property selection.

**Milestone 2 — Core economic gameplay**
- Introduce player identities and seed points.
- Implement property acquisition.
- Implement server-side ownership.
- Implement property income.
- Implement depreciation and maintenance.

**Milestone 3 — Exploration and progression**
- Introduce GPS verification.
- Implement location-based discovery.
- Implement puzzles and rewards.
- Implement daily tasks and backlog.

**Milestone 4 — Community gameplay**
- Implement town-hall creation.
- Implement membership.
- Implement shared treasuries.
- Implement collective property acquisition.
- Implement territorial influence.

**Milestone 5 — Balancing and expansion**
- Balance the economic model.
- Introduce more locations.
- Add achievements and leaderboards.
- Improve map visuals.
- Introduce additional social and community features.

# 17. Build Agent Instructions

Treat this document as the initial product specification, not as permission to make arbitrary gameplay decisions.

Before implementation:

1. Review the specification and identify ambiguities.
2. Propose a domain model for players, properties, town-halls, transactions, tasks, puzzles and geographic locations.
3. Identify the main architectural decisions and technical risks.
4. Propose an implementation plan with clear milestones.
5. Identify which values should be configurable.
6. Highlight any assumptions that require product-owner approval.

Do not silently invent complex gameplay rules.

Prefer simple, extensible mechanics that can be balanced and expanded later.

Keep game logic separate from rendering, geographic calculations and user-interface code.

Prioritise a working, playable vertical slice over building large amounts of infrastructure without demonstrating gameplay.

The ultimate objective is to create a persistent, socially engaging virtual Colombo that players have a reason to explore, invest in, maintain and build together.
