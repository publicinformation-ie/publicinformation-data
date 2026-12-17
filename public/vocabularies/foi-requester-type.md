# FOI requester type

This vocabulary holds 16 terms. It is generated from `reference/semantics/schemes/foi-requester-type.yml` and is not edited by hand.

The sixteen canonical requester categories the pipeline assigns to the `requester_type` field of FOI disclosure logs. They are the categories public bodies use, not a harmonised scale: several overlap (Journalist and Media; Individual, Member of the Public and Public; Personal and Non-Personal), are not merged, and must not be summed as if they were distinct groups.

- Version: 1.0.0 (active); steward: PublicInformation.ie
- Namespace: `https://data.publicinformation.ie/ns/foi-requester-type#`
- JSON: [foi-requester-type.json](foi-requester-type.json)
- CSV: [foi-requester-type.csv](foi-requester-type.csv) (CSVW metadata: [foi-requester-type.csv-metadata.json](foi-requester-type.csv-metadata.json))
- SKOS Turtle: [foi-requester-type.ttl](foi-requester-type.ttl)
- Resolver page: [/ns/foi-requester-type/](https://data.publicinformation.ie/ns/foi-requester-type)

A term URI has the form `https://data.publicinformation.ie/ns/foi-requester-type#<notation>`, for example `https://data.publicinformation.ie/ns/foi-requester-type#journalist`.

## `journalist`: Journalist

A requester the body records as a journalist.

Scope: Overlaps Media: bodies use either label for press requests. The two are not merged; do not treat them as disjoint or sum them as distinct groups.

## `other`: Other

A requester the body records as other, or simply as an applicant, without a more specific category.

Scope: A residual category whose content differs between bodies.

## `member-of-the-public`: Member of the Public

A requester the body records as a member of the public.

Scope: Overlaps Individual and Public. They are not merged; do not sum them as if disjoint.

## `non-personal`: Non-Personal

A request the body records as non-personal: for information that is not about the requester.

Scope: Describes the kind of request rather than the kind of requester, and is the counterpart of Personal.

## `client`: Client

A requester the body records as a client of the body or of its services.

## `business-interest-group`: Business/Interest Group

A requester the body records as a business, company or interest group.

## `elected-oireachtas`: Elected-Oireachtas

A requester the body records as a member of the Oireachtas or a public representative acting through the Oireachtas.

Scope: Overlaps Elected-Unknown: some bodies record only 'public representative'.

## `elected-councillor`: Elected-Councillor

A requester the body records as a local authority councillor.

## `elected-unknown`: Elected-Unknown

A requester the body records as an elected representative or politician without saying at which level.

Scope: May include Oireachtas members and councillors; do not add it to Elected-Oireachtas or Elected-Councillor.

## `media`: Media

A requester the body records as media, press or a reporter.

Scope: Overlaps Journalist. The two are not merged; do not treat them as disjoint or sum them as distinct groups.

## `individual`: Individual

A requester the body records as an individual or private individual.

Scope: Overlaps Member of the Public and Public. They are not merged; do not sum them as if disjoint.

## `personal`: Personal

A request the body records as personal: for information about the requester.

Scope: Describes the kind of request rather than the kind of requester, and is the counterpart of Non-Personal.

## `staff`: Staff

A requester the body records as one of its own staff.

## `public`: Public

A requester the body records simply as the public.

Scope: Overlaps Member of the Public and Individual. They are not merged; do not sum them as if disjoint.

## `solicitor`: Solicitor

A requester the body records as a solicitor or legal firm, including one acting for a client.

## `appellant`: Appellant

A person appealing a decision, such as a licensing decision, who is recorded by the body as an appellant.
