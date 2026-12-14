ALTER TABLE document_index
    DROP CONSTRAINT document_index_status_check,
    ADD CONSTRAINT document_index_status_check
        CHECK (status IN ('queued', 'processing', 'indexed', 'failed', 'partial'));
