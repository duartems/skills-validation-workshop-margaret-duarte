#!/usr/bin/env python3
"""Setup Vertex AI Search Data Store and index gardening PDF guides.

This script:
1. Creates a Cloud Storage bucket (if not already existing) and uploads `./guides/*.pdf`.
2. Creates an Unstructured Vertex AI Search Data Store (`gardening-guides`) in Discovery Engine.
3. Imports the PDF documents from Cloud Storage into the Data Store.
4. Outputs the exact DATASTORE_ID for `.env`.
"""

import os
import sys
import glob
from dotenv import load_dotenv
import google.auth
from google.cloud import storage
from google.cloud import discoveryengine_v1 as discoveryengine

load_dotenv()

PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "qwiklabs-gcp-01-cc2b3ad61472")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
DATASTORE_ID = "gardening-guides"
BUCKET_NAME = f"gardening-guides-{PROJECT_ID}"
COLLECTION = "default_collection"

def main():
    print(f"[*] Initializing Google Cloud setup for project: {PROJECT_ID}")
    creds, default_proj = google.auth.default()
    creds = creds.with_quota_project(PROJECT_ID)

    # 1. Cloud Storage Bucket & Upload
    storage_client = storage.Client(credentials=creds, project=PROJECT_ID)
    try:
        bucket = storage_client.get_bucket(BUCKET_NAME)
        print(f"[+] Found existing GCS bucket: gs://{BUCKET_NAME}")
    except Exception:
        print(f"[*] Creating GCS bucket: gs://{BUCKET_NAME} in US multi-region...")
        bucket = storage_client.create_bucket(BUCKET_NAME, location="US")
        print(f"[+] Created GCS bucket: gs://{BUCKET_NAME}")

    guides = glob.glob("guides/*.pdf")
    if not guides:
        print("[-] No PDF guides found in ./guides/")
        sys.exit(1)

    print(f"[*] Uploading {len(guides)} PDF guide(s) to gs://{BUCKET_NAME}/guides/...")
    for guide_path in guides:
        blob_name = f"guides/{os.path.basename(guide_path)}"
        blob = bucket.blob(blob_name)
        blob.upload_from_filename(guide_path)
        print(f"  -> Uploaded: gs://{BUCKET_NAME}/{blob_name}")

    # 2. Discovery Engine Data Store
    ds_client = discoveryengine.DataStoreServiceClient(credentials=creds)
    parent = f"projects/{PROJECT_ID}/locations/{LOCATION}/collections/{COLLECTION}"
    full_ds_path = f"{parent}/dataStores/{DATASTORE_ID}"

    print(f"[*] Checking Vertex AI Search Data Store: {full_ds_path}...")
    try:
        ds = ds_client.get_data_store(name=full_ds_path)
        print(f"[+] Found existing DataStore: {ds.name}")
    except Exception:
        print(f"[*] Creating new DataStore '{DATASTORE_ID}'...")
        data_store = discoveryengine.DataStore(
            display_name="Gardening Resource Guides",
            industry_vertical=discoveryengine.IndustryVertical.GENERIC,
            solution_types=[discoveryengine.SolutionType.SOLUTION_TYPE_SEARCH],
            content_config=discoveryengine.DataStore.ContentConfig.CONTENT_REQUIRED,
        )
        operation = ds_client.create_data_store(
            parent=parent,
            data_store=data_store,
            data_store_id=DATASTORE_ID,
        )
        print("[*] Waiting for DataStore creation operation to complete...")
        ds = operation.result()
        print(f"[+] Created DataStore: {ds.name}")

    # 3. Import Documents into Data Store
    print(f"[*] Importing PDF documents from gs://{BUCKET_NAME}/guides/* into DataStore...")
    doc_client = discoveryengine.DocumentServiceClient(credentials=creds)
    gcs_uri = f"gs://{BUCKET_NAME}/guides/*"
    gcs_source = discoveryengine.GcsSource(
        input_uris=[gcs_uri],
    )
    import_request = discoveryengine.ImportDocumentsRequest(
        parent=f"{full_ds_path}/branches/default_branch",
        gcs_source=gcs_source,
        auto_generate_ids=True,
        reconciliation_mode=discoveryengine.ImportDocumentsRequest.ReconciliationMode.INCREMENTAL,
    )
    import_op = doc_client.import_documents(request=import_request)
    print(f"[*] Import operation started: {import_op.operation.name}")
    print("[*] Waiting for document ingestion and indexing to complete...")
    import_result = import_op.result()
    print(f"[+] Document import completed successfully: {import_result}")

    print("\n" + "="*70)
    print("SUCCESS: Vertex AI Search Data Store is configured and indexed!")
    print(f"DATASTORE_ID={full_ds_path}")
    print("="*70)

if __name__ == "__main__":
    main()
