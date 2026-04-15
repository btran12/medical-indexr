# Medical Indexr

This stack builds an AWS-native ICD-10 search index using S3, Python Lambda, DynamoDB, and API Gateway.

## Architecture

1. Upload the CMS ICD order files to the stack-created S3 bucket.
2. Invoke the indexer Lambda.
3. The indexer parses both ICD-10-CM (`i10cm`) and ICD-10-PCS (`i10pcs`) order files.
4. It tokenizes each long description, removes filler words, normalizes simple plurals, and expands common ICD-10-PCS abbreviations.
5. It writes a DynamoDB single-table inverted index.
6. API Gateway calls the query Lambda to search one or more words and return matching codes.

By default, the CloudFormation stack also configures the S3 bucket to invoke the indexer Lambda automatically when `.txt` files are uploaded. The indexer infers the ICD year from keys like `2026/icd10cm_order_2026.txt` or `2027/icd10pcs_order_2027.txt`, so multiple years can live in the same bucket and DynamoDB table.

## DynamoDB Shape

The table uses `pk` and `sk` only.

Code metadata item:

```json
{
  "pk": "CODE#2026#i10cm#A000",
  "sk": "META",
  "entityType": "CODE",
  "version": "2026",
  "system": "i10cm",
  "code": "A000",
  "isHeader": false,
  "longDescription": "Cholera due to Vibrio cholerae 01, biovar cholerae",
  "tokens": ["01", "biovar", "cholera", "cholerae", "vibrio"]
}
```

Token lookup item:

```json
{
  "pk": "TOKEN#2026#cholera",
  "sk": "i10cm#0#A000",
  "entityType": "TOKEN_CODE",
  "version": "2026",
  "system": "i10cm",
  "code": "A000",
  "isHeader": false,
  "matchedToken": "cholera"
}
```

This makes word search efficient because the query Lambda can perform DynamoDB `Query` calls against exact token partitions like `TOKEN#2026#ventricle`. Token rows intentionally stay small; after the query Lambda finds matching code keys, it uses DynamoDB `BatchGetItem` to fetch the full code descriptions from the `CODE` items.

## Files

- `infrastructure/cloudformation.yaml`: self-contained CloudFormation stack with inline Python Lambda code.
- `lambdas/indexer/app.py`: readable Python source for the indexer Lambda.
- `lambdas/query/app.py`: readable Python source for the query Lambda.
- `lambdas/shared/tokenizer.py`: shared tokenizer source used by the readable Lambda files.
- `lambdas/shared/parser.py`: shared ICD fixed-width parser source used by the readable indexer file.
- `scripts/validate_parse.py`: optional local parser/tokenizer validation script.

The CloudFormation template is intentionally self-contained. You can import/deploy it without packaging the `lambdas` folder.

## Deploy

Deploy the stack from the AWS Console by importing `infrastructure/cloudformation.yaml`, or use the AWS CLI:

```powershell
aws cloudformation deploy `
  --template-file infrastructure/cloudformation.yaml `
  --stack-name medical-indexr `
  --capabilities CAPABILITY_NAMED_IAM
```

If you want to choose the S3 bucket name yourself:

```powershell
aws cloudformation deploy `
  --template-file infrastructure/cloudformation.yaml `
  --stack-name medical-indexr `
  --capabilities CAPABILITY_NAMED_IAM `
  --parameter-overrides DataBucketName=your-globally-unique-bucket-name
```

Automatic indexing is enabled by default. To deploy without the S3 upload trigger:

```powershell
aws cloudformation deploy `
  --template-file infrastructure/cloudformation.yaml `
  --stack-name medical-indexr `
  --capabilities CAPABILITY_NAMED_IAM `
  --parameter-overrides AutoIndexOnUpload=false
```

## Upload Data

After the stack creates the S3 bucket, upload these files with this key structure:

```text
2026/icd10cm_order_2026.txt
2026/icd10pcs_order_2026.txt
```

The local files are currently:

```text
data/2026/icd10cm_order_2026.txt
data/2026/icd10pcs_order_2026.txt
```

When `AutoIndexOnUpload=true`, uploading either yearly order file invokes the indexer Lambda. The indexer expects both order files for that same year to exist, so the first upload may fail if the matching CM/PCS file is not there yet; once both files are uploaded, the next upload or a manual invoke will index both systems for that year.

## Adding A New Year

Upload the new files under a matching year prefix and filename:

```text
2027/icd10cm_order_2027.txt
2027/icd10pcs_order_2027.txt
```

The indexer derives `2027` from the S3 key and stores the new data separately in DynamoDB using versioned keys. Existing `2026` data remains queryable.

To query a specific year, pass `version`:

```text
/codes?q=cholera&version=2027
```

You can also use:

```text
/codes?q=cholera&version=latest
/codes?q=cholera&version=all
```

`version=latest` searches the newest indexed year. `version=all` searches every indexed year and returns mixed-year results.

## Run The Indexer

If automatic indexing is disabled, or if you want to rerun indexing manually after both files are uploaded, invoke the indexer Lambda:

```powershell
aws lambda invoke `
  --function-name medical-indexr-icd-indexer `
  --payload '{"version":"2026"}' `
  response.json
```

The indexer writes both code metadata items and token lookup items. DynamoDB batch writes are already used under the hood, but DynamoDB limits each `BatchWriteItem` request to 25 items, so a full-year index still requires many write batches. Token lookup rows are kept small to reduce write volume and improve indexing time.

## Query The API

Use the `QueryApiUrl` CloudFormation output:

```text
GET /codes?q=cerebral%20ventricle&systems=i10pcs&limit=25
```

Examples:

```text
/codes?q=cholera
/codes?q=cerebral%20ventricle&systems=i10pcs
/codes?q=gallbladder%20drainage&mode=all
/codes?q=gallbladder%20drainage&mode=any
/codes?q=cholera&version=latest
/codes?q=cholera&version=all
```

By default, multi-word queries use `mode=all`, meaning every query token must match the code description. Use `mode=any` to return codes matching at least one token. If `version` is omitted, the query Lambda searches the stack default ICD version.

## Web App

A static browser app is available in `web/`. It is already configured to call:

```text
https://c2kbu77pf2.execute-api.us-east-1.amazonaws.com/codes
```

Open `web/index.html` in a browser, or serve it locally:

```powershell
cd web
python -m http.server 8080
```

Then visit:

```text
http://localhost:8080
```

The app supports query words, `latest`/`all`/specific-year search, CM/PCS filtering, all-word versus any-word mode, and result limits.

## Local Validation

If Python is available locally:

```powershell
python scripts/validate_parse.py
```

This validates parsing/tokenization only. It does not call AWS.
