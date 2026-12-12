---
title: "Virtual data cube generation and maintenance (preview)"
description: "Learn how collection-level virtual cube generation and maintenance builds on existing data cube ingestion and cloud optimization in Microsoft Planetary Computer Pro."
author: beharris
ms.author: beharris
ms.service: planetary-computer-pro
ms.topic: concept-article
ms.date: 12/11/2026
---

# Virtual data cube generation and maintenance (preview)

Microsoft Planetary Computer Pro already supports ingestion, cloud
optimization, and visualization of multidimensional data cube assets.
The [data cube overview](https://learn.microsoft.com/azure/planetary-computer/data-cube-overview)
describes that foundation: ingesting NetCDF, HDF5, Zarr, and GRIB2 assets,
generating Kerchunk manifests for eligible NetCDF and HDF5 assets, and
using those references for efficient cloud access.

Virtual data cube generation and maintenance builds on that support.
It adds a collection-level analytical dataset over compatible assets,
with a saved definition that controls how they are selected and combined.
Instead of opening and combining individual files for each analysis, you
work with a logical dataset organized around its variables, coordinates,
and dimensions. Explicit maintenance operations keep the generated cube
aligned with changes to its selected sources.

> [!IMPORTANT]
> Virtual data cube generation and maintenance is in private preview and
> must be enabled for your GeoCatalog. Capabilities and interfaces are
> subject to change. The workflow described here uses explicit generation
> and maintenance operations; ingestion alone does not keep a cube current.

## From optimized assets to collection-level analysis

The existing ingestion workflow makes individual data cube assets easier
to discover, access, and visualize. For eligible NetCDF and HDF5 assets,
Kerchunk manifests map array chunks to byte ranges in the source files.
STAC data cube enrichment can describe variables and dimensions, and
Explorer and the tiling APIs preferentially use available manifests.
Existing Zarr ingestion also supports append and sync through item
reingestion.

Those capabilities remain useful. However, an archive can contain many
individually optimized files that an analytical application still needs
to select, validate, and combine. This preview extends the workflow to
address three needs:

1. **Analyze across files, not just within an asset.** A weather archive
   might contain a separate NetCDF file for every forecast time. A saved
   cube definition brings compatible sources together along a dimension
   such as time, so applications can analyze the resulting dataset without
   repeating that assembly for each analysis.
1. **Preserve meaningful differences between datasets.** Different forecast
   runs can predict the same valid time. Grouping by initialization time
   keeps those runs distinct rather than mixing them into one time series.
   Within each group, compatible arrays can be concatenated for analysis.
1. **Maintain the combined dataset as sources change.** New forecasts,
   corrected inputs, and changed selections need to be reflected in the
   generated cube. Explicit update and reconciliation operations manage
   those contributions without rewriting every source measurement.

| Area | Existing data cube support | What this preview adds |
| --- | --- | --- |
| Organization | STAC items describe individual data cube assets and can expose their variables and dimensions. | A saved definition selects compatible assets and specifies how to combine them. |
| Reference-based access | Kerchunk manifests optimize access to eligible NetCDF and HDF5 assets. | An Icechunk-backed virtual dataset references compatible source chunks across the selected assets. |
| Analysis | Applications can access individual assets; Explorer and tiling APIs use available manifests. | Compatible analytical clients can work with a generated collection-level dataset or one of its groups. |
| Maintenance | Reingestion can append or sync an ingested Zarr asset. | Update and reconcile maintain contributions to a generated cube according to its saved definition. |

The preview complements the existing ingestion and visualization workflow;
it does not require replacing every data cube asset with a generated cube.
Use the [existing overview](https://learn.microsoft.com/azure/planetary-computer/data-cube-overview)
for ingestion, enrichment, and asset-level Zarr update behavior. Use this
article to understand the additional generation and maintenance lifecycle.

## What makes a data cube virtual?

Like the Kerchunk optimization described in the existing overview, virtual
cube generation uses references rather than rewriting the measurements.
The additional step is arranging compatible source chunks into a combined
array layout, with Icechunk managing the output's committed snapshots.

A virtual cube stores array metadata, coordinates, and references to data
chunks in existing source files. It does not create another full copy of
the measurement data during cube generation.

The output is an Icechunk-backed Zarr dataset. Zarr describes the arrays
and their encoding; Icechunk manages committed snapshots of the metadata
and chunk references. A compatible reader follows those references to
retrieve the source byte ranges needed for an analysis.

This approach avoids rewriting all measurements into a new consolidated
array. It still requires storage for metadata and indexes, and I/O to
inspect sources, construct the cube, and read data. Reading a small subset
can require fetching and decoding a larger source chunk.

Cube generation is also separate from ingestion. Ingestion can copy or
transform source assets according to the collection's configuration. A
virtual cube references the selected assets available after that workflow;
"virtual" does not mean that ingestion never copies data.

## When to use a virtual cube

Use a virtual cube when you have compatible multidimensional data split
across files and want to:

- Analyze a time series without manually combining its source files.
- Work with selected variables from a larger collection.
- Keep forecast runs, models, or scenarios in separate logical groups.
- Incorporate compatible additions or corrections over time.
- Use Python and xarray-compatible tools for downstream analysis.

A virtual cube is not a general-purpose conversion or reprojection step.
Its source arrays must fit a compatible layout without rewriting their
measurement chunks. An incompatible spatial grid, encoding, or chunk
layout can require preprocessing or a different output.

## Define, generate, and publish a cube

The workflow separates the saved definition from the generated dataset.

1. **Prepare the source collection.** Ingest the assets you want to use
   and confirm that the selected files are available and compatible.
1. **Save a cube definition.** Choose the source collection, asset keys,
   optional STAC filter, variables, concatenation dimension, and grouping
   rules. The definition is a reusable recipe, not the output itself.
1. **Start generation.** The create operation resolves the selection,
   inspects source metadata, validates compatibility, and constructs the
   virtual array layout. Generation is asynchronous; monitor the operation
   to determine its outcome.
1. **Discover the published output.** The generated cube is exposed as a
   collection-level STAC asset with media type `application/vnd.icechunk`.
   Use that asset and its group metadata to locate the dataset.

Saving or editing a definition does not generate or modify the published
cube. Multiple named definitions can represent different selections from
the same collection.

## Organize dimensions and groups

**Concatenation** joins compatible arrays along a dimension, such as time.
The other dimensions and the selected variables must remain compatible.
The virtual workflow preserves source chunk encodings rather than
rechunking measurements to force incompatible files into one array.

**Grouping** separates datasets according to STAC item properties. Each
combination of grouping values identifies an independent output group,
rather than automatically becoming another axis in one rectangular array.

For example, forecast files can contain overlapping valid times from
different initialization cycles. Grouping by initialization time keeps
those forecasts distinct. Within each group, the compatible files can be
concatenated along their time coordinate. Different cycles can have
different numbers of forecast steps.

Choose the variables, concatenation dimension, and grouping policy before
the initial build. Changing the published cube's output layout requires
a new output, not an ordinary incremental update.

## Maintain a cube as sources change

Maintenance is explicit in this preview. Adding, editing, or deleting a
STAC item does not automatically update an existing cube.

These operations are separate from the Zarr **append** and **sync**
reingestion behaviors described in the
[existing data cube overview](https://learn.microsoft.com/azure/planetary-computer/data-cube-overview#zarr-ingestion-and-data-updates).
Append and sync update the ingested contents of a Zarr asset. Cube update
and reconcile maintain the logical contributions of selected STAC items
and assets to a generated output. Reingesting a source asset does not,
by itself, maintain a generated cube that references it.

Choose the operation according to whether you know the complete set of
affected items:

| Situation | Operation | What it does |
| --- | --- | --- |
| First build from a saved definition | Create | Generates the initial output from the selected sources. |
| Known additions, corrections, or deletions within an existing output group | Update | Re-evaluates the identified items and preserves contributions outside that scope. |
| Unknown changes, drift, or an edited source-selection policy | Reconcile | Compares the complete saved selection with the output and aligns membership. |
| A new group is needed in a grouped cube | Reconcile | Initializes the group from the saved selection; update requires an existing group. |

An update identifies the changed STAC items, not just the new files to
append. Within that scope, maintenance evaluates whether each item still
contributes to the cube. Compatible contributions can be added, replaced,
or removed. Removing a contribution from a cube does not delete the
underlying STAC item or source file.

If you edit the definition's selection, such as its filter or asset keys,
reconcile the affected output groups before resuming incremental updates.
For grouped cubes, maintenance targets an individual group. Do not assume
that completing one group's operation reconciles every group.

Maintenance is asynchronous. Check the operation result and the definition's
reconciliation state before submitting dependent work. Conditional requests
and an active-operation guard protect against stale or overlapping changes;
clients must handle conflicts rather than blindly resubmitting requests.

## Read and analyze the output

Use an Icechunk-compatible client to open the published collection asset.
For grouped output, select the appropriate group before analyzing its
variables. Python workflows can use Icechunk with Zarr and xarray to work
with the dataset lazily and load values when an analysis needs them.

Readers need access both to the generated repository and to the referenced
source data. Credentials, network access, and source retention must remain
valid for the duration of the analysis.

Opening a cube does not load every measurement into memory. Actual read
cost and performance depend on the requested subset, source chunk layout,
compression, storage access, and client behavior. Virtual generation does
not automatically optimize chunking for every analysis pattern.

## Preserve the source data

> [!WARNING]
> A cube snapshot preserves references, not historical copies of the source
> bytes. Overwriting or deleting a referenced source can invalidate the
> current cube or older snapshots. A read can fail if a referenced source
> has changed, even when the snapshot itself still exists.

Plan source retention alongside cube maintenance. Where historical reads
are required, keep the exact referenced source versions available and
addressable. Do not assume that retaining an Icechunk snapshot or enabling
storage versioning alone makes a mutable source URL resolve to its old
contents.

For corrections, preserve the original source version when historical
access is required, make the corrected source available, and maintain the
cube against the corrected selection. Reconciliation can update the current
cube; it cannot recover overwritten source bytes for earlier snapshots.

## Preview scope and limitations

- **API-first lifecycle:** This overview describes the explicit create,
  update, and reconcile workflow. Automatic event-driven maintenance and
  retention scheduling are not included.
- **Compatible inputs:** NetCDF4/HDF5 inputs are the basis of the validated
  workflow described here. Not every file with a NetCDF or HDF extension
  has a compatible structure, encoding, or chunk layout. HDF4 is not HDF5
  and is not supported by this workflow. This scope does not replace the
  broader ingestion format support described in the existing overview.
- **Virtual output:** This overview covers Icechunk-backed virtual cubes,
  not materialized or rechunked outputs.
- **Stable output layout:** Changes to output variables, grouping, or the
  physical array layout require a new output. Maintenance is not a way to
  introduce arbitrary schema changes or re-encode incompatible sources.
- **Group-scoped maintenance:** Groups are independent datasets; do not
  treat multi-group maintenance as one archive-wide atomic change.
- **Source-dependent history:** Snapshot availability does not guarantee
  historical readability when referenced files are modified or removed.

The saved definition, published collection asset, and referenced source
data have distinct lifecycles. Deleting a definition does not delete its
published asset, and removing cube membership does not manage source-data
retention for you.

## Related content

- [Data cubes in Microsoft Planetary Computer Pro overview](https://learn.microsoft.com/azure/planetary-computer/data-cube-overview)
- [Supported data types in Microsoft Planetary Computer Pro](https://learn.microsoft.com/azure/planetary-computer/supported-data-types)
