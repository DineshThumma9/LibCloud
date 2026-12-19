
REPOS_QUERY = """
query GetUserRepositories($owner: String!, $cursor: String) {
  user(login: $owner) {
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: [OWNER]
      orderBy: { field: PUSHED_AT, direction: DESC }
    ) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        name
        nameWithOwner
        isFork
        isPrivate
        url
        pushedAt
        diskUsage
        defaultBranchRef {
          target {
            oid
          }
        }
      }
    }
  }
}
"""



REPO_DEP_FRAGMENT = """
fragment RepoDeps on Repository {
  dockerfile: object(expression: "HEAD:Dockerfile") { id }
  dockerfile_lower: object(expression: "HEAD:dockerfile") { id }
  docker_compose: object(expression: "HEAD:docker-compose.yml") { id }
  docker_compose_yaml: object(expression: "HEAD:docker-compose.yaml") { id }
  compose_yaml: object(expression: "HEAD:compose.yaml") { id }
  dependencyGraphManifests(first: 20) {
    nodes {
      filename
      dependencies(first: 100) {
        nodes {
          packageName
          requirements
          packageManager
        }
      }
    }
  }
}
"""


REPO_DEP_QUERY = """
query GetRepoDependencies($owner: String!, $repo: String!) {
  repository(owner: $owner, name: $repo) {
    ...RepoDeps
  }
}
""" + REPO_DEP_FRAGMENT


def build_batch_repo_dep_query(owner: str, repos: list[str]) -> tuple[dict, dict[str, str]]:
    """Build an aliased GraphQL query for a batch of repositories."""
    var_defs = ["$owner: String!"]
    fields = []
    variables: dict[str, str] = {"owner": owner}
    alias_map: dict[str, str] = {}
    for idx, repo_name in enumerate(repos):
        alias = f"r{idx}"
        var_defs.append(f"${alias}: String!")
        fields.append(f"{alias}: repository(owner: $owner, name: ${alias}) {{ ...RepoDeps }}")
        variables[alias] = repo_name
        alias_map[alias] = repo_name

    query = (
        f"query GetBatchRepoDependencies({', '.join(var_defs)}) {{\n  "
        + "\n  ".join(fields)
        + "\n}\n"
        + REPO_DEP_FRAGMENT
    )
    return {"query": query, "variables": variables}, alias_map



IMAGE_QUERY = """
query GetLibImage($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    homepageUrl
    usesCustomOpenGraphImage
    openGraphImageUrl

    readme: object(expression: "HEAD:README.md") {
      ... on Blob { text }
    }
    readme_lower: object(expression: "HEAD:readme.md") {
      ... on Blob { text }
    }
    readme_rst: object(expression: "HEAD:README.rst") {
      ... on Blob { text }
    }

    logo_root: object(expression: "HEAD:logo.svg") {
      ... on Blob { text }
    }
    logo_assets: object(expression: "HEAD:assets/logo.svg") {
      ... on Blob { text }
    }
    logo_docs: object(expression: "HEAD:docs/logo.svg") {
      ... on Blob { text }
    }
    logo_github: object(expression: "HEAD:.github/logo.svg") {
      ... on Blob { text }
    }
  }
}
"""
