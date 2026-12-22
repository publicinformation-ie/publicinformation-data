# Transport lifecycle stages

This vocabulary holds 20 terms. It is generated from the transport RACI master and is not edited by hand.

- Namespace: `https://data.publicinformation.ie/ns/transport-stage#`
- JSON: [transport-stage.json](transport-stage.json)
- CSV: [transport-stage.csv](transport-stage.csv) (CSVW metadata: [transport-stage.csv-metadata.json](transport-stage.csv-metadata.json))
- SKOS Turtle: [transport-stage.ttl](transport-stage.ttl)
- Resolver page: [/ns/transport-stage/](https://data.publicinformation.ie/ns/transport-stage)

A term URI has the form `https://data.publicinformation.ie/ns/transport-stage#<notation>`, for example `https://data.publicinformation.ie/ns/transport-stage#S1`.

Not every term is a step in a sequence. Some are project steps. Others, such as enforcement, are continuing functions.

Know these steps by other names? See the [stage crosswalk](../latest/transport-raci/stage-crosswalk.md).

| Notation | Name | Function | Placement | Reason |
|---|---|---|---|---|
| `S1` | Policy and strategy | Policy | confirmed |  |
| `S2` | Network and investment planning | Planning | confirmed |  |
| `S3` | Allocation to project | Budget and funding | confirmed |  |
| `S4` | Sponsorship and funding application | Budget and funding | candidate | This is the applicant's side of funding. |
| `S5` | Appraisal and design | Implementation | candidate | Appraisal could be planning. |
| `S5G` | Gateway and acceptance decision | none | none | This term mixes funder, technical and statutory decisions. |
| `S6` | Environmental assessment, screening and exemption check | Implementation | candidate | The determination is regulatory. |
| `S7a` | Statutory consent: LA development | Regulation | candidate | This term names a legal route, not a function. |
| `S7b` | Statutory consent: road traffic works | Regulation | candidate | This term names a legal route, not a function. |
| `S7c` | Statutory consent: application or appeal to ACP | Regulation | candidate | This term names a legal route, not a function. It also holds the application. |
| `S7D` | Statutory determination | Regulation | candidate | This term also fixes the status of land. |
| `S8` | Land and rights acquisition | Implementation | candidate | Compulsory purchase is a legal power. |
| `S9` | Procurement and contract award | Implementation | confirmed |  |
| `S10` | Construction and implementation | Implementation | confirmed |  |
| `S11` | Operation and service management | Operation and maintenance | candidate | The source limits this function to physical assets. |
| `S12` | Maintenance and renewal | Operation and maintenance | confirmed |  |
| `S13a` | Rules and bye-laws | Regulation | confirmed |  |
| `S13b` | Licences, permits and orders | Regulation | confirmed |  |
| `S14` | Enforcement | Regulation | candidate | The source puts supervising compliance under monitoring. |
| `S15` | Monitoring, close-out and reporting | Monitoring and evaluation | confirmed |  |
