# Spec Delta

## Purpose

Defines how `data.publicinformation.ie` is served and published, so that published URLs stay stable, deploys are safe to repeat, and the size of the corpus is not limited by the host.

## ADDED Requirements

### Requirement: The homepage is served by the data site
The root URL SHALL return a page that links to every published dataset, the documents index and the user guides. It SHALL NOT redirect to another host.

#### Scenario: Visitor opens the root URL
- **WHEN** a client requests `https://data.publicinformation.ie/`
- **THEN** it gets status 200 with the dataset list, and no redirect to github.com

#### Scenario: New dataset published
- **WHEN** a dataset is added to `public/latest/` but is missing from the homepage
- **THEN** CI fails and names the dataset
