# The lab image plus the source changes from crewAI PR 9844, and nothing else from it.
# From the folder that holds pr-9844.diff (gh pr diff 9844 -R crewAIInc/crewAI > pr-9844.diff):
#   docker build -f pr_9844.Dockerfile -t crashlab-pr9844 .
FROM repo-lab
RUN apt-get update -qq && apt-get install -y -qq patch
COPY pr-9844.diff pr_9844.py ./
# Only the diff that was read before running it, at commit f7321e24b2020c9d81d9e833258dca64439af063.
RUN echo "fcc1081991a531777f941a16b3f1183b2f57d82f7814baf6d58fba7b0f97ea47  pr-9844.diff" | sha256sum -c
# Leave out the PR's test file, which comes last. The PR's branch is older than 1.15.55, which has one
# more line (_written_by) right after the changed lines in runtime.py. --fuzz=1 lets patch ignore it.
RUN sed '/^diff --git a.lib.crewai.tests/,$d' pr-9844.diff \
    | patch -p5 --fuzz=1 -d /usr/local/lib/python3.12/site-packages/crewai
