# Model aliases ending in `-azure`

The `roles` (grader, simulated user, auditor) and `mini.target` entries in `instances/*/manifest.yaml` are kept exactly
as they were when the published runs were made. Several name an alias ending in `-azure`:

| alias | model | used in manifests as |
|---|---|---|
| `gpt-6-sol-azure` | GPT-6 Sol | grader (most incidents), simulated user |
| `gpt-6-astra-azure` | GPT-6 Astra | grader (a few incidents) |
| `gpt-6-luna-azure` | GPT-6 Luna | simulated user / mini target |
| `kimi-k3.1-pro-azure` | Kimi K3.1 Pro | auditor (`ib calibrate`) |

For the published runs these aliases pointed at an Azure deployment of the model. The run logs record the route used
(the `runs.provider_route` and `runs.endpoint` columns of the dataset).

## What these names point to in this kit

`config/models.yaml` currently maps each `-azure` alias to the same model on OpenRouter, so with an
`OPENROUTER_API_KEY` no manifest needs editing. You can point an alias at any provider in `config/providers.yaml`
instead (OpenAI, Anthropic, Azure, a local server), for example
`gpt-6-sol-azure: {provider: openai, model: <OpenAI model id>}` with `OPENAI_API_KEY` in `.env`. The name is kept only
so the manifests match the runs. The same model on a different route can behave slightly differently (provider safety
filters, default settings), so reruns may not match the published numbers exactly.

## Using your own Azure deployment

1. Add a provider to `config/providers.yaml`, for example:

   ```yaml
   azure_openai:                            # GPT-6 models: Responses API (function tools + reasoning need it)
     inspect: openai-api/azure
     model_args: {responses_api: true}
     base_url: ${AZURE_OPENAI_BASE_URL}     # e.g. https://<your-resource>.openai.azure.com/openai/v1
     api_key_env: AZURE_OPENAI_API_KEY
     pricing: table
   azure_openai_chat:                       # other Foundry models (e.g. Kimi): chat completions
     inspect: openai-api/azure
     base_url: ${AZURE_OPENAI_BASE_URL}
     api_key_env: AZURE_OPENAI_API_KEY
     pricing: table
   ```

2. Point the aliases at it in `config/models.yaml`, using your deployment names:

   ```yaml
   gpt-6-sol-azure:     {provider: azure_openai, model: <your-gpt-6-sol-deployment>}
   kimi-k3.1-pro-azure: {provider: azure_openai_chat, model: <your-kimi-deployment>}
   ```

3. Put `AZURE_OPENAI_BASE_URL` and `AZURE_OPENAI_API_KEY` in `.env`.

## Overriding a role for one run

Any role can be overridden on the command line without editing files, for example
`ib run <id> --model gpt-6-luna --role judge=gpt-6-sol --role user=openrouter:openai/gpt-6-sol`.
