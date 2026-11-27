from flask import Blueprint, g, jsonify, request
from pydantic import ValidationError

from ..decorators import require_auth, require_role
from ..extensions import db
from ..models import Supplier
from ..responses import validation_error
from ..schemas.suppliers import PatchSupplierProfileRequest
from ..services.visibility import visible_supplier_ids

suppliers_bp = Blueprint("suppliers", __name__)


# Owners: public profiles ----------------------------------------------------

@suppliers_bp.get("/suppliers")
@require_auth
@require_role("OWNER")
def list_suppliers():
    suppliers = (
        Supplier.query
        .filter(Supplier.id.in_(visible_supplier_ids(g.current_user)))
        .order_by(Supplier.company_name)
        .all()
    )
    return jsonify({"items": [s.to_public_dict() for s in suppliers]}), 200


@suppliers_bp.get("/suppliers/<uuid:supplier_id>")
@require_auth
@require_role("OWNER")
def get_supplier(supplier_id):
    supplier = Supplier.query.filter(
        Supplier.id == supplier_id,
        Supplier.id.in_(visible_supplier_ids(g.current_user)),
    ).first()
    if supplier is None:
        return jsonify({"error": "Not found."}), 404
    return jsonify(supplier.to_public_dict()), 200


# Suppliers: their own profile -----------------------------------------------

def _own_profile():
    return Supplier.query.filter_by(user_id=g.current_user.id).first()


@suppliers_bp.get("/supplier/profile")
@require_auth
@require_role("SUPPLIER")
def get_own_profile():
    supplier = _own_profile()
    if supplier is None:
        return jsonify({"error": "Not found."}), 404
    return jsonify(supplier.to_dict()), 200


@suppliers_bp.patch("/supplier/profile")
@require_auth
@require_role("SUPPLIER")
def update_own_profile():
    supplier = _own_profile()
    if supplier is None:
        return jsonify({"error": "Not found."}), 404

    try:
        body = PatchSupplierProfileRequest.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        return validation_error(exc)

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(supplier, field, value)
    db.session.commit()
    return jsonify(supplier.to_dict()), 200
