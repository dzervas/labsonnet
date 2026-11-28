local lab = import '../../labsonnet/main.libsonnet';
local app = lab.new('identity', 'example:v1') + lab.withPort({ port: 8080 });
local init = {
  name: 'prepare',
  image: 'init:v1',
  env: [{ name: 'INIT_ENV', value: 'init' }],
  volumeMounts: [{ name: 'shared', mountPath: '/init' }],
  securityContext: { runAsUser: 2000 },
};
local podOverrides =
  lab.withPodSpecOverrides({
    dnsPolicy: 'Default',
    terminationGracePeriodSeconds: 10,
    containers+: [{ name: 'sidecar', image: 'sidecar:v1' }],
  })
  + lab.withPodSpecOverrides({ dnsPolicy: 'ClusterFirst', affinity: { podAffinity: {} } });

{
  labeled_deployment: app + lab.withPodLabels({ team: 'platform', app: 'identity' }),
  labeled_statefulset: app + lab.withType('StatefulSet') + lab.withHeadlessService()
                          + lab.withPodLabels({ team: 'platform' }),
  invalid_identity_label: app + lab.withPodLabels({ app: 'other' }),
  invalid_generated_label: app + lab.withPodLabels({ name: 'other' }),
  invalid_statefulset_label: app + lab.withType('StatefulSet') + lab.withHeadlessService()
                               + lab.withPodLabels({ 'app.kubernetes.io/name': 'other' }),
  security_defaults: app,
  security_overrides: app + lab.withPodSecurityContext({
    fsGroup: null, fsGroupChangePolicy: null,
    runAsNonRoot: false, runAsUser: 0, supplementalGroups: [],
  }),
  init_container_security_contexts: app
    + lab.withInitContainer({ name: 'inherit', image: 'init:v1' })
    + lab.withInitContainer({
      name: 'prepare',
      image: 'init:v1',
      securityContext: {
        runAsUser: 2000,
        runAsGroup: 2000,
        readOnlyRootFilesystem: false,
        capabilities: { add: ['CHOWN'] },
      },
    })
    + lab.withInitContainer({
      name: 'check',
      image: 'init:v1',
      securityContext: { capabilities: { drop: ['NET_RAW'] } },
    })
    + lab.withSecurityContext({ readOnlyRootFilesystem: true }),
  init_container_inheritance: app
    + lab.withEnv({ APP_ENV: 'app' })
    + lab.withExistingPVC('shared', 'shared-pvc')
    + lab.withVolumeMount('/app', 'shared')
    + lab.withSecurityContext({ readOnlyRootFilesystem: true })
    + lab.withInitContainer(init { name: 'inherit-all' })
    + lab.withInitContainer(init { name: 'no-env' }, inherit={ env: false })
    + lab.withInitContainer(init { name: 'no-mounts' }, inherit={ volumeMounts: false })
    + lab.withInitContainer(init { name: 'inherit-neither' }, inherit={ env: false, volumeMounts: false }),
  invalid_init_container_inherit_object: app + lab.withInitContainer(init, inherit=[]),
  invalid_init_container_inherit_flag: app + lab.withInitContainer(init, inherit={ env: 'false' }),
  invalid_init_container_inherit_field: app + lab.withInitContainer(init, inherit={ securityContext: false }),
  pod_spec_overrides_deployment: app
    + lab.withAffinity({ nodeAffinity: {} })
    + podOverrides,
  pod_spec_overrides_statefulset: app + lab.withType('StatefulSet')
    + podOverrides
    + lab.withAffinity({ nodeAffinity: {} }),
  invalid_pod_spec_overrides: app + lab.withPodSpecOverrides([]),
}
