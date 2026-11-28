from support import JsonnetTestCase


class WorkloadTests(JsonnetTestCase):
    def test_pod_labels_preserve_workload_and_service_selectors(self):
        for name in ("labeled_deployment", "labeled_statefulset"):
            with self.subTest(name=name):
                app = self.render_case("workloads", name)
                spec = app["workload"]["spec"]
                labels = spec["template"]["metadata"]["labels"]
                self.assertEqual(labels["team"], "platform")
                selectors = [
                    spec["selector"]["matchLabels"],
                    app["service"]["spec"]["selector"],
                ]
                if name == "labeled_statefulset":
                    selectors.append(app["headlessService"]["spec"]["selector"])
                for selector in selectors:
                    self.assertTrue(selector)
                    for key, value in selector.items():
                        self.assertEqual(labels[key], value)
        for name in (
            "invalid_identity_label",
            "invalid_generated_label",
            "invalid_statefulset_label",
        ):
            with self.subTest(name=name):
                self.assert_render_failure(
                    "workloads", name, "pod labels must not override selector labels"
                )

    def test_security_defaults_and_explicit_null_removal(self):
        app = self.render_case("workloads", "security_defaults")
        pod = app["workload"]["spec"]["template"]["spec"]
        context = pod["containers"][0]["securityContext"]
        self.assertIs(context["runAsNonRoot"], True)
        self.assertIs(context["allowPrivilegeEscalation"], False)
        self.assertEqual(context["capabilities"]["drop"], ["ALL"])
        self.assertEqual(pod["securityContext"]["fsGroup"], context["runAsUser"])

        app = self.render_case("workloads", "security_overrides")
        context = app["workload"]["spec"]["template"]["spec"]["securityContext"]
        self.assertNotIn("fsGroup", context)
        self.assertNotIn("fsGroupChangePolicy", context)
        self.assertIs(context["runAsNonRoot"], False)
        self.assertEqual(context["runAsUser"], 0)
        self.assertEqual(context["supplementalGroups"], [])

    def test_init_containers_can_override_inherited_security_contexts(self):
        app = self.render_case("workloads", "init_container_security_contexts")
        pod = app["workload"]["spec"]["template"]["spec"]
        shared = pod["containers"][0]["securityContext"]
        inherited, prepare, check = pod["initContainers"]

        self.assertEqual(shared["runAsUser"], 1000)
        self.assertIs(shared["readOnlyRootFilesystem"], True)
        self.assertEqual(shared["capabilities"], {"drop": ["ALL"]})
        self.assertEqual(inherited["securityContext"], shared)
        self.assertEqual(
            prepare["securityContext"],
            {
                **shared,
                "runAsUser": 2000,
                "runAsGroup": 2000,
                "readOnlyRootFilesystem": False,
                "capabilities": {"add": ["CHOWN"], "drop": ["ALL"]},
            },
        )
        self.assertEqual(
            check["securityContext"],
            {**shared, "capabilities": {"drop": ["NET_RAW"]}},
        )

    def test_init_containers_can_opt_out_of_env_and_mount_inheritance(self):
        app = self.render_case("workloads", "init_container_inheritance")
        pod = app["workload"]["spec"]["template"]["spec"]
        containers = {container["name"]: container for container in pod["initContainers"]}
        main = pod["containers"][0]
        self.assertEqual([env["name"] for env in main["env"]], ["APP_ENV"])
        self.assertEqual([mount["mountPath"] for mount in main["volumeMounts"]], ["/app"])

        for name, inherit_env, inherit_mounts in (
            ("inherit-all", True, True),
            ("no-env", False, True),
            ("no-mounts", True, False),
            ("inherit-neither", False, False),
        ):
            with self.subTest(name=name):
                container = containers[name]
                self.assertEqual(
                    container["env"],
                    (main["env"] if inherit_env else [])
                    + [{"name": "INIT_ENV", "value": "init"}],
                )
                self.assertEqual(
                    container["volumeMounts"],
                    (main["volumeMounts"] if inherit_mounts else [])
                    + [{"name": "shared", "mountPath": "/init"}],
                )
                self.assertEqual(
                    container["securityContext"],
                    {**main["securityContext"], "runAsUser": 2000},
                )

    def test_init_container_inherit_requires_supported_boolean_flags(self):
        for name, diagnostic in (
            ("object", "inherit must be an object"),
            ("flag", "inherit accepts only boolean env and volumeMounts flags"),
            ("field", "inherit accepts only boolean env and volumeMounts flags"),
        ):
            with self.subTest(name=name):
                self.assert_render_failure(
                    "workloads", f"invalid_init_container_inherit_{name}", diagnostic
                )

    def test_pod_spec_overrides_compose_after_generated_settings(self):
        for name in ("pod_spec_overrides_deployment", "pod_spec_overrides_statefulset"):
            with self.subTest(name=name):
                app = self.render_case("workloads", name)
                spec = app["workload"]["spec"]
                pod = spec["template"]["spec"]
                self.assertEqual(pod["dnsPolicy"], "ClusterFirst")
                self.assertEqual(pod["terminationGracePeriodSeconds"], 10)
                self.assertEqual(pod["affinity"], {"podAffinity": {}})
                self.assertEqual(
                    [container["name"] for container in pod["containers"]],
                    ["identity", "sidecar"],
                )
                self.assertEqual(pod["securityContext"]["fsGroup"], 1000)
                for key, value in spec["selector"]["matchLabels"].items():
                    self.assertEqual(spec["template"]["metadata"]["labels"][key], value)

    def test_pod_spec_overrides_require_an_object(self):
        self.assert_render_failure(
            "workloads", "invalid_pod_spec_overrides",
            "withPodSpecOverrides requires an object",
        )
