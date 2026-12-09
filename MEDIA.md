# Publishing video previews

The gallery resolves preview keys in `media.json` through Astorie's CloudFront domain. The S3 origin is `mqg-assets-prod` in `us-west-2`. Video files belong under `seedance-2.5/videos/`.

Prepare a CSV with `case_id,file,rights_reference` columns. Match each case ID to the catalog and use an H.264 MP4 that Astorie can redistribute. Add the optional `clip_number` column for cases with multiple clips. The default is `1`. The file path can be relative to the CSV. Keep the inventory and its rights references outside the public repository.

Run the uploader with AWS CLI credentials for the Astorie profile and `ffprobe`.

```sh
python3 scripts/publish_media.py /path/to/inventory.csv
```

The uploader validates the inventory, checks playback through the CDN, and writes the verified keys to `media.json`. Commit the updated manifest to make the previews available in the gallery. The public manifest contains case IDs and object keys.
