import yaml
from django.test import TestCase
from rest_framework.test import APIClient


class DRFOpenAPISchemaTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _get_schema_dict(self):
        response = self.client.get("/api/schema/")
        self.assertEqual(response.status_code, 200)
        return yaml.safe_load(response.content.decode("utf-8"))

    def test_schema_endpoint_returns_valid_openapi(self):
        schema = self._get_schema_dict()
        self.assertIn("openapi", schema)
        self.assertIn("paths", schema)
        self.assertEqual(schema["info"]["title"], "TalentHire DRF API")
        self.assertEqual(schema["info"]["version"], "1.0.0")

    def test_swagger_and_redoc_ui_load(self):
        swagger_res = self.client.get("/api/docs/")
        self.assertEqual(swagger_res.status_code, 200)

        redoc_res = self.client.get("/api/redoc/")
        self.assertEqual(redoc_res.status_code, 200)

    def test_all_five_drf_endpoints_and_methods_present(self):
        paths = self._get_schema_dict()["paths"]
        expected = {
            "/api/drf/categories/": "get",
            "/api/drf/locations/states/": "get",
            "/api/drf/locations/districts/": "get",
            "/api/drf/locations/cities/": "get",
            "/api/drf/support/inquiry/": "post",
        }
        for path, method in expected.items():
            self.assertIn(path, paths, f"Missing path in schema: {path}")
            self.assertIn(method, paths[path], f"Missing {method.upper()} on {path}")

    def test_location_query_parameters_documented(self):
        paths = self._get_schema_dict()["paths"]

        states_params = {
            p["name"] for p in paths["/api/drf/locations/states/"]["get"]["parameters"]
        }
        self.assertIn("country", states_params)

        districts_params = {
            p["name"] for p in paths["/api/drf/locations/districts/"]["get"]["parameters"]
        }
        self.assertTrue({"state_id", "state", "q"}.issubset(districts_params))

        cities_params = {
            p["name"] for p in paths["/api/drf/locations/cities/"]["get"]["parameters"]
        }
        self.assertTrue(
            {"district_id", "district", "state_id", "state", "q"}.issubset(cities_params)
        )

    def test_support_request_fields_and_auth_documented(self):
        schema = self._get_schema_dict()
        support_op = schema["paths"]["/api/drf/support/inquiry/"]["post"]

        # Auth required (no empty security override)
        self.assertIn("security", support_op)
        self.assertTrue(len(support_op["security"]) > 0)

        # Public endpoint does not require authentication
        categories_op = schema["paths"]["/api/drf/categories/"]["get"]
        self.assertFalse(categories_op.get("security"))

        # Request body references SupportInquiry fields (subject, message)
        req_schema = support_op["requestBody"]["content"]["application/json"]["schema"]
        if "$ref" in req_schema:
            ref_name = req_schema["$ref"].split("/")[-1]
            resolved = schema["components"]["schemas"][ref_name]
        else:
            resolved = req_schema
        self.assertIn("subject", resolved["properties"])
        self.assertIn("message", resolved["properties"])
        self.assertTrue({"subject", "message"}.issubset(set(resolved.get("required", []))))

    def test_existing_drf_endpoints_continue_working(self):
        self.assertEqual(self.client.get("/api/drf/categories/").status_code, 200)
        self.assertEqual(self.client.get("/api/drf/locations/states/").status_code, 200)
