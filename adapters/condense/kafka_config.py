"""Shared connection/resource checks; never load or print credential files."""
import re


class ConfigurationError(ValueError):
    """Application-authored field-name diagnostics, safe to log without values."""


def required(env, names):
    missing = [name for name in names if not env.get(name, '').strip()]
    if missing:
        raise ConfigurationError('missing environment variable names: ' + ', '.join(missing))


def connection_settings(env):
    required(env, ('KAFKA_BOOTSTRAP_SERVERS', 'KAFKA_SECURITY_PROTOCOL'))
    protocol = env['KAFKA_SECURITY_PROTOCOL']
    if protocol not in {'PLAINTEXT', 'SSL', 'SASL_PLAINTEXT', 'SASL_SSL'}:
        raise ConfigurationError('unsupported security protocol')
    config = {'bootstrap.servers': env['KAFKA_BOOTSTRAP_SERVERS'], 'security.protocol': protocol}
    if protocol.startswith('SASL'):
        required(env, ('KAFKA_SASL_MECHANISM', 'KAFKA_SASL_USERNAME', 'KAFKA_SASL_PASSWORD'))
        if env['KAFKA_SASL_MECHANISM'] not in {'PLAIN', 'SCRAM-SHA-256', 'SCRAM-SHA-512'}:
            raise ConfigurationError('unsupported SASL mechanism; use client spelling with hyphens')
        config.update({'sasl.mechanism': env['KAFKA_SASL_MECHANISM'],
                       'sasl.username': env['KAFKA_SASL_USERNAME'],
                       'sasl.password': env['KAFKA_SASL_PASSWORD']})
    if env.get('KAFKA_SSL_CA_LOCATION'):
        config['ssl.ca.location'] = env['KAFKA_SSL_CA_LOCATION']
    return config


def check_resources(env, names):
    required(env, ('KAFKA_TOPIC_PREFIX', *names))
    for name in names:
        if not env[name].startswith(env['KAFKA_TOPIC_PREFIX']):
            raise ConfigurationError(name + ' must start with assigned prefix')


def error_label(error):
    """Only Kafka symbolic error names, never server text/configuration values."""
    try:
        name = error.name()
        return name if isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_]{1,100}', name) else 'UNKNOWN'
    except Exception:
        return 'UNKNOWN'


def ensure_topics(client, topics, one_partition=False):
    # Omitting topic= is deliberate: requesting a nonexistent named topic can
    # trigger broker auto-creation on some metadata APIs.
    metadata = client.list_topics(timeout=10)
    for topic in topics:
        item = metadata.topics.get(topic)
        if item is None or item.error is not None:
            raise RuntimeError('required_topic_unavailable')
        if one_partition and set(item.partitions) != {0}:
            raise RuntimeError('matching_requires_single_partition_topics')
    return metadata


def commit_confirmed(consumer, message):
    result = consumer.commit(message=message, asynchronous=False)
    if isinstance(result, list) and any(partition.error is not None for partition in result):
        raise RuntimeError('input_offset_commit_unconfirmed')
