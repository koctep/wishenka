"""Shared SQL predicates for wishlist access in notification queries."""


def wishlist_access_via_grant_sql(list_alias: str = "l", user_expr: str = ":uid") -> str:
    """Return a predicate for membership or a current share-link grant.

    Arguments must be trusted SQL identifiers or expressions, never user input.
    """
    return (
        "(EXISTS (SELECT 1 FROM wl_members m "
        f"WHERE m.wishlist_id={list_alias}.id AND m.user_id={user_expr}) OR "
        "EXISTS (SELECT 1 FROM wl_share_access sa "
        f"WHERE sa.wishlist_id={list_alias}.id AND sa.user_id={user_expr} "
        f"AND sa.public_token={list_alias}.public_token))"
    )


def accessible_favorite_exists_sql(list_alias: str = "l", user_expr: str = ":uid") -> str:
    """Return a predicate for a favorite backed by a current access grant."""
    return (
        "EXISTS (SELECT 1 FROM wl_favorites f "
        f"WHERE f.wishlist_id={list_alias}.id AND f.user_id={user_expr} "
        f"AND {wishlist_access_via_grant_sql(list_alias, user_expr)})"
    )
