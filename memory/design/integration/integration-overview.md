# Model & Agent Integration

## Research Objective

Daedalus aims to support both direct model calls and tasks delegated to agents. We want to use existing agents and experiment with our own execution loops. Our initial focus is on large language models (LLMs).

## Integration Map

Both examples use the same [Project Memory](../memory/memory-overview.md#memory-lifecycle) task.

> Which memory activities will Daedalus study first, and where is that recorded?

Read down either column to follow a path from model to result. Read across a row to compare one concept. The numbers help us refer to choices in discussion. Runtime order can vary.

| Concept | What it means | A · Direct model call | B · Delegated agent task |
|---|---|---|---|
| 01 Model type and identity | What kind of model does the work, and who developed it? | LLM · Anthropic [Claude Sonnet 4.6](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-6.html) | LLM · OpenAI [gpt-oss-20b](https://openai.com/index/introducing-gpt-oss/) |
| 02 Weight access | Can the operator obtain the model weights? | Closed weights | Open weights under Apache 2.0 |
| 03 Inference | What runs the model weights? | Bedrock manages the inference engine | We run [vLLM](https://developers.openai.com/cookbook/articles/gpt-oss/run-vllm) |
| 04 Deployment | Where do inference and task execution run? | AWS runs inference. The caller runs locally. | A self-hosted GPU server runs inference. Codex runs locally. |
| 05 Service provider | Who supplies the model endpoint? | Amazon Bedrock | We operate the endpoint |
| 06 Model API | How does the model client request inference? | Bedrock Converse | Responses API served by vLLM |
| 07 Authentication | How does the client authenticate to that endpoint? | [AWS credentials](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html) | An API key configured for the model endpoint |
| 08 Execution control | Who selects context and decides what to do next? | Daedalus supplies the relevant excerpt and calls once | Codex finds the document using read-only tools and decides when to answer |
| 09 Caller interface | What does Daedalus invoke directly? | An AWS SDK method | The Codex CLI via [`codex exec --json`](https://developers.openai.com/codex/noninteractive/) |
| 10 Observable results | What can the caller inspect afterward? | The response and reported usage | The answer and emitted events, including tool activity |

These examples illustrate possible configurations. We have yet to test either path in Daedalus. Path B depends on [Codex and vLLM](https://docs.vllm.ai/en/latest/serving/integrations/codex/) supporting the required tool calls with the chosen model.

## Using the Map

- **Change the model.** [gpt-oss-20b on Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-20b.html) changes rows 01 and 02 in A while keeping the provider and Converse API in rows 05 and 06.
- **Change the client.** Calling [Converse through the AWS CLI](https://docs.aws.amazon.com/cli/latest/reference/bedrock-runtime/converse.html) changes row 09 in A. Daedalus still controls the task in row 08.
